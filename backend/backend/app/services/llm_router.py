from __future__ import annotations

import logging
from pathlib import Path
import time
from typing import Any, Callable

from app.core.config import settings
from app.models.entities import CLASSIFY_LABELS

logger = logging.getLogger(__name__)


# Multi-label needles (first match wins for single-label; all matches for clubbed packs).
_HEURISTIC_RULES: list[tuple[str, list[str]]] = [
    (
        "commercial_invoice",
        ["commercial invoice", "tax invoice", "final invoice", "invoice no", "invoice number"],
    ),
    (
        "packing_list",
        ["packing list", "export packing list", "weight tally", "carton summary"],
    ),
    (
        "bill_of_lading",
        [
            "bill of lading",
            "ocean bill of lading",
            "b/l no",
            "bl no",
            "shipped on board",
            "combined transport bill of lading",
        ],
    ),
    (
        "certificate_of_origin",
        [
            "certificate of origin",
            "country of origin",
            "non-preferential",
            "chamber of commerce and industry",
            "chamber of commerce",
        ],
    ),
    (
        "insurance",
        [
            "insurance policy",
            "insurance certificate",
            "marine cargo insurance",
            "marine cargo",
            "insured value",
            "cargo insurance",
            "general insurance",
        ],
    ),
    (
        "letter_of_credit",
        [
            "issue of a documentary credit",
            "swift mt700",
            "mt700",
            "mt 700",
            "form of documentary credit",
            "form of doc credit",
            "irrevocable documentary credit",
            "documentary credit no",
            "letter of credit",
            "documentary credit",
        ],
    ),
    (
        "arai_type_approval",
        [
            "arai",
            "automotive research association",
            "type approval certificate",
            "component type approval",
        ],
    ),
    (
        "qq_certificate",
        [
            "q&q",
            "q & q",
            "quality and quantity",
            "dip test",
            "independent inspector",
            "quantity and quality",
        ],
    ),
    (
        "test_certificate",
        [
            "test certificate",
            "test report",
            "conformity certificate",
            "metallurgical",
            "nabl",
            "spectrometric",
        ],
    ),
    (
        "bis_certificate",
        ["bureau of indian standards", "bis licence", "bis license", "crs registration"],
    ),
    (
        "wpc_eta",
        ["wpc", "equipment type approval", "eta certificate"],
    ),
]


def _normalize_label(label: str) -> str:
    import re

    raw = (label or "").strip().lower().replace(" ", "_").replace("-", "_")
    raw = re.sub(r"[^a-z_]", "", raw)
    aliases = {
        "lc": "letter_of_credit",
        "loc": "letter_of_credit",
        "mt700": "letter_of_credit",
        "coo": "certificate_of_origin",
        "bl": "bill_of_lading",
        "bol": "bill_of_lading",
        "dip_test": "qq_certificate",
        "qq": "qq_certificate",
        "quality_quantity": "qq_certificate",
        "arai": "arai_type_approval",
        "type_approval": "arai_type_approval",
    }
    raw = aliases.get(raw, raw)
    if raw in CLASSIFY_LABELS:
        return raw
    return "other" if raw else "other"


def _extract_prompt(doc_type: str, text: str) -> str:
    return (
        f"Extract fields from this {doc_type} as one JSON object.\n"
        "Rules:\n"
        "- Copy values exactly as printed. Do not infer a value, and do not use today's date.\n"
        "- seller is the exporting company, never the authorized signatory. Put the signatory in signatory.\n"
        "- date is the invoice date only. A signature date goes in signatory_date. A bank date goes in bank_date.\n"
        "- port_of_loading is the port name only. Do not prepend the country.\n"
        "- If both an FOB value and a CIF total are printed, fob_amount is the FOB value and amount is the CIF total.\n"
        "- line_items is an array with one object per goods row. Each object has part_no, description, "
        "hs_code, qty, unit, unit_price, line_total. Include every goods row. Use an empty string for a missing cell.\n"
        "- Also include, when printed: invoice_number, buyer, currency, vessel, port_of_discharge, "
        "origin_country, lc_number, bl_number.\n"
        "- Numbers stay strings. Return JSON only.\n\n"
        f"{text[:12000]}"
    )


class LLMRouter:
    """Groq primary with multi-key fallback; Gemini for vision/extract backup."""

    def __init__(self) -> None:
        self._groq_keys = settings.groq_api_keys()
        self._groq_index = 0
        self.gemini_key = settings.gemini_api_key
        self._genai_client = None

    def _get_genai_client(self):
        if self._genai_client is None and self.gemini_key:
            try:
                from google import genai
                self._genai_client = genai.Client(api_key=self.gemini_key)
            except Exception as exc:
                logger.warning("Could not initialize google-genai client: %s", exc)
        return self._genai_client

    def _gemini_models(self) -> list[str]:
        models = [settings.gemini_vision_model]
        models.extend(getattr(settings, "gemini_fallback_models", ["gemini-3.8-flash", "gemini-3.5-flash-lite"]))
        return list(dict.fromkeys(m.strip() for m in models if m and m.strip()))

    @property
    def groq_key(self) -> str | None:
        if not self._groq_keys:
            return None
        return self._groq_keys[self._groq_index % len(self._groq_keys)]

    @property
    def groq_enabled(self) -> bool:
        return bool(self._groq_keys)

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_key)

    def _rotate_groq_key(self) -> bool:
        if len(self._groq_keys) <= 1:
            return False
        self._groq_index = (self._groq_index + 1) % len(self._groq_keys)
        logger.warning("Rotated Groq API key → slot %s/%s", self._groq_index + 1, len(self._groq_keys))
        return True

    def _with_retries(self, fn: Callable, *args, **kwargs):
        delay = settings.llm_backoff_base_seconds
        last_exc: Exception | None = None
        max_attempts = max(settings.llm_max_retries, 3) * max(1, len(self._groq_keys) or 1)
        for attempt in range(max_attempts):
            try:
                return fn(*args, **kwargs)
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                msg = str(exc).lower()
                # Fast failover: if model quota is exhausted or model is retired/404, don't loop on same model
                if any(t in msg for t in ("quota exceeded", "resource_exhausted", "404", "not_found", "not found", "no longer available")):
                    raise exc
                rate_or_auth = any(
                    token in msg
                    for token in ("429", "rate", "quota", "limit", "401", "403", "invalid api key", "authentication")
                )
                if rate_or_auth and self._rotate_groq_key():
                    time.sleep(min(delay, 2.0))
                    continue
                if any(token in msg for token in ("429", "rate", "503", "unavailable", "high demand")):
                    if attempt >= 2:
                        raise exc
                    backoff = max(delay, 2.0)
                    time.sleep(backoff + (0.5 * attempt))
                    delay *= 1.5
                    continue
                raise
        assert last_exc is not None
        raise last_exc

    def classify_document(self, text: str) -> tuple[str, float, str]:
        # Fast heuristic pass first: saves LLM latency and rate-limit quota if clear match
        h_label, h_conf, h_src = self._heuristic_classify(text)
        if h_label != "other" and h_conf >= 0.70:
            return h_label, h_conf, h_src

        if getattr(settings, "ocr_primary_engine", "gemini") == "gemini" and self.gemini_enabled:
            try:
                return self._gemini_classify(text)
            except Exception as exc:
                logger.warning("Gemini classify failed (%s) — falling back to Groq/heuristics", exc)
        if self.groq_enabled:
            try:
                return self._groq_classify(text)
            except Exception:
                pass
        if self.gemini_enabled and getattr(settings, "ocr_primary_engine", "gemini") != "gemini":
            try:
                return self._gemini_classify(text)
            except Exception:
                pass
        return self._heuristic_classify(text)

    def detect_all_doc_types(self, text: str) -> list[str]:
        """Return every known doc type present in text (clubbed HTML/PDF packs)."""
        found = self._heuristic_detect_all(text)
        if self.groq_enabled and text.strip():
            try:
                for label in self._groq_detect_all(text):
                    if label not in found and label != "other":
                        found.append(label)
            except Exception:
                pass
        return [t for t in found if t and t != "other"]

    def extract_fields(self, doc_type: str, text: str) -> tuple[dict[str, Any], str]:
        if getattr(settings, "ocr_primary_engine", "gemini") == "gemini" and self.gemini_enabled:
            try:
                fields, model = self._gemini_extract(doc_type, text)
                if _useful_fields(fields):
                    return fields, model
            except Exception as exc:
                logger.warning("Gemini extract failed (%s) — falling back to Groq/heuristics", exc)
        if self.groq_enabled:
            try:
                fields, model = self._groq_extract(doc_type, text)
                if _useful_fields(fields):
                    return fields, model
            except Exception:
                if self.gemini_enabled and getattr(settings, "ocr_primary_engine", "gemini") != "gemini":
                    try:
                        fields, model = self._gemini_extract(doc_type, text)
                        if _useful_fields(fields):
                            return fields, model
                    except Exception:
                        pass
        elif self.gemini_enabled and getattr(settings, "ocr_primary_engine", "gemini") != "gemini":
            try:
                fields, model = self._gemini_extract(doc_type, text)
                if _useful_fields(fields):
                    return fields, model
            except Exception:
                pass
        return self._heuristic_extract(doc_type, text), "heuristic"

    def vision_ocr(self, image_path: str) -> tuple[str, float, str]:
        # Prioritize Gemini OCR when configured as primary engine
        if getattr(settings, "ocr_primary_engine", "gemini") == "gemini":
            if self.gemini_enabled:
                try:
                    res = self._gemini_vision(image_path)
                    if res[0].strip():
                        return res
                except Exception as exc:
                    logger.warning("Gemini vision_ocr failed on %s: %s", image_path, exc)
            if self.groq_enabled:
                try:
                    res = self._groq_vision(image_path)
                    if res[0].strip():
                        return res
                except Exception as exc:
                    logger.warning("Groq vision_ocr fallback failed on %s: %s", image_path, exc)
        else:
            if self.groq_enabled:
                try:
                    res = self._groq_vision(image_path)
                    if res[0].strip():
                        return res
                except Exception as exc:
                    logger.warning("Groq vision_ocr failed on %s: %s", image_path, exc)
            if self.gemini_enabled:
                try:
                    res = self._gemini_vision(image_path)
                    if res[0].strip():
                        return res
                except Exception as exc:
                    logger.warning("Gemini vision_ocr fallback failed on %s: %s", image_path, exc)

        return "", 0.0, "unavailable"

    def _groq_classify(self, text: str) -> tuple[str, float, str]:
        from groq import Groq

        labels = ", ".join(CLASSIFY_LABELS)
        prompt = (
            "Classify this trade document page into ONE of: "
            f"{labels}.\n"
            "Reply with ONLY the label.\n\n"
            f"{text[:4000]}"
        )

        def call():
            client = Groq(api_key=self.groq_key)
            return client.chat.completions.create(
                model=settings.groq_classify_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=32,
            )

        completion = self._with_retries(call)
        label = _normalize_label(completion.choices[0].message.content or "other")
        return label, 0.85, settings.groq_classify_model

    def _groq_detect_all(self, text: str) -> list[str]:
        import json

        from groq import Groq

        labels = ", ".join(t for t in CLASSIFY_LABELS if t != "other")
        prompt = (
            "This may be a multi-document trade pack (clubbed PDF or HTML dossier).\n"
            f"List EVERY document type present from: {labels}.\n"
            'Return JSON only: {"doc_types": ["commercial_invoice", "..."]}\n\n'
            f"{text[:12000]}"
        )

        def call():
            client = Groq(api_key=self.groq_key)
            return client.chat.completions.create(
                model=settings.groq_classify_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                response_format={"type": "json_object"},
                max_tokens=256,
            )

        completion = self._with_retries(call)
        raw = completion.choices[0].message.content or "{}"
        data = json.loads(raw)
        rows = data.get("doc_types") or data.get("types") or []
        out: list[str] = []
        for item in rows:
            label = _normalize_label(str(item))
            if label != "other" and label not in out:
                out.append(label)
        return out

    def _groq_extract(self, doc_type: str, text: str) -> tuple[dict[str, Any], str]:
        import json

        from groq import Groq

        prompt = _extract_prompt(doc_type, text)

        def call():
            client = Groq(api_key=self.groq_key)
            return client.chat.completions.create(
                model=settings.groq_extract_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                response_format={"type": "json_object"},
                max_tokens=4096,
            )

        completion = self._with_retries(call)
        raw = completion.choices[0].message.content or "{}"
        return json.loads(raw), settings.groq_extract_model

    def _gemini_classify(self, text: str) -> tuple[str, float, str]:
        labels = ", ".join(CLASSIFY_LABELS)
        prompt = (
            "Classify this trade document page into ONE of: "
            f"{labels}.\n"
            "Reply with ONLY the label name.\n\n"
            f"{text[:4000]}"
        )
        candidate_models = self._gemini_models()
        client = self._get_genai_client()
        if client:
            from google.genai import types
            for model_name in candidate_models:
                try:
                    cfg_kwargs = {
                        "temperature": 0.0,
                        "max_output_tokens": 32,
                        "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
                    }
                    if "lite" not in model_name.lower():
                        cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                    cfg = types.GenerateContentConfig(**cfg_kwargs)

                    def call():
                        return client.models.generate_content(
                            model=model_name,
                            contents=prompt,
                            config=cfg,
                        )
                    completion = self._with_retries(call)
                    label = _normalize_label(completion.text or "other")
                    return label, 0.90, f"gemini/{model_name}"
                except Exception as exc:
                    logger.warning("Gemini classify with %s failed: %s", model_name, exc)
                    continue

        try:
            import google.generativeai as genai
            genai.configure(api_key=self.gemini_key)
            for model_name in candidate_models:
                try:
                    model = genai.GenerativeModel(model_name)
                    resp = self._with_retries(model.generate_content, prompt)
                    label = _normalize_label(resp.text or "other")
                    return label, 0.90, f"gemini/{model_name}"
                except Exception as exc:
                    logger.warning("google.generativeai classify with %s failed: %s", model_name, exc)
                    continue
        except Exception:
            pass

        return self._heuristic_classify(text)

    def _gemini_extract(self, doc_type: str, text: str) -> tuple[dict[str, Any], str]:
        import json
        prompt = _extract_prompt(doc_type, text)
        candidate_models = self._gemini_models()

        client = self._get_genai_client()
        if client:
            from google.genai import types
            for model_name in candidate_models:
                try:
                    cfg_kwargs = {
                        "temperature": 0.0,
                        "max_output_tokens": 4096,
                        "response_mime_type": "application/json",
                        "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
                    }
                    if "lite" not in model_name.lower():
                        cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                    cfg = types.GenerateContentConfig(**cfg_kwargs)

                    def call():
                        return client.models.generate_content(
                            model=model_name,
                            contents=prompt,
                            config=cfg,
                        )
                    completion = self._with_retries(call)
                    raw = (completion.text or "{}").strip()
                    return json.loads(raw), f"gemini/{model_name}"
                except Exception as exc:
                    logger.warning("Gemini extract with %s failed: %s", model_name, exc)
                    continue

        try:
            import google.generativeai as genai
            genai.configure(api_key=self.gemini_key)
            for model_name in candidate_models:
                try:
                    model = genai.GenerativeModel(model_name)
                    resp = self._with_retries(model.generate_content, prompt)
                    raw = (resp.text or "{}").strip()
                    raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
                    return json.loads(raw), f"gemini/{model_name}"
                except Exception as exc:
                    logger.warning("google.generativeai extract with %s failed: %s", model_name, exc)
                    continue
        except Exception:
            pass

        return self._heuristic_extract(doc_type, text), "heuristic"

    def _gemini_vision(self, image_path: str) -> tuple[str, float, str]:
        path = Path(image_path)
        if not path.exists():
            logger.warning("Image path does not exist for Gemini vision: %s", image_path)
            return "", 0.0, "missing_file"

        from PIL import Image, ImageOps

        try:
            img = Image.open(path)
            img = ImageOps.exif_transpose(img)
            if img.mode not in ("RGB", "L"):
                img = img.convert("RGB")
            # If dimensions are excessively huge (>3500px), downscale to preserve clarity and payload budget
            max_side = max(img.size)
            if max_side > 3500:
                scale = 3500 / max_side
                img = img.resize((int(img.width * scale), int(img.height * scale)), Image.Resampling.LANCZOS)
        except Exception as exc:
            logger.error("Failed to load/orient image for Gemini OCR (%s): %s", path.name, exc)
            return "", 0.0, "image_load_error"

        prompt = (
            "You are an expert optical character recognition (OCR) engine specialized in international trade finance documents "
            "(including Commercial Invoices, Bills of Lading, Letters of Credit MT700, Packing Lists, Certificates of Origin, Insurance Certificates, and Inspection Reports).\n\n"
            "INSTRUCTIONS:\n"
            "1. Transcribe all text, numbers, dates, currency codes, and identifiers verbatim with 100% precision.\n"
            "2. Preserve the document layout: represent itemized goods tables, weight summaries, container breakdowns, and specifications as clean markdown tables.\n"
            "3. Accurately transcribe headers, labels, and their values (e.g. Invoice Number, Date, Seller/Shipper, Buyer/Consignee, Port of Loading, Port of Discharge, Total CIF/FOB Amount, LC Number, BL Number).\n"
            "4. Record legible stamps as [Stamp: <text>] and signatures as [Signed: <name/title>].\n"
            "5. Return ONLY the transcribed document content without introductory, conversational, or markdown wrapper comments."
        )

        candidate_models = self._gemini_models()
        client = self._get_genai_client()
        if client:
            from google.genai import types
            for model_name in candidate_models:
                try:
                    cfg_kwargs = {
                        "temperature": 0.0,
                        "max_output_tokens": 8192,
                        "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
                    }
                    if "lite" not in model_name.lower():
                        cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                    cfg = types.GenerateContentConfig(**cfg_kwargs)

                    def call():
                        return client.models.generate_content(
                            model=model_name,
                            contents=[img, prompt],
                            config=cfg,
                        )
                    resp = self._with_retries(call)
                    text = (resp.text or "").strip()
                    if text:
                        conf = 0.95 if len(text) > 80 else 0.85
                        logger.info("Gemini OCR succeeded on %s using %s (%d chars)", path.name, model_name, len(text))
                        return text, conf, f"gemini/{model_name}"
                except Exception as exc:
                    logger.warning("Gemini vision model '%s' failed on %s: %s", model_name, path.name, exc)
                    continue

        try:
            import google.generativeai as genai
            genai.configure(api_key=self.gemini_key)
            for model_name in candidate_models:
                try:
                    model = genai.GenerativeModel(model_name)
                    resp = self._with_retries(model.generate_content, [prompt, img])
                    text = (resp.text or "").strip()
                    if text:
                        conf = 0.95 if len(text) > 80 else 0.85
                        logger.info("google.generativeai OCR succeeded on %s using %s", path.name, model_name)
                        return text, conf, f"gemini/{model_name}"
                except Exception as exc:
                    logger.warning("google.generativeai vision model '%s' failed on %s: %s", model_name, path.name, exc)
                    continue
        except Exception as exc:
            logger.error("All Gemini vision attempts failed on %s: %s", path.name, exc)

        return "", 0.0, "gemini_failed"

    def _groq_vision(self, image_path: str) -> tuple[str, float, str]:
        import base64
        from pathlib import Path

        from groq import Groq

        data = base64.b64encode(Path(image_path).read_bytes()).decode("utf-8")
        mime = "image/png" if image_path.lower().endswith(".png") else "image/jpeg"

        def call():
            client = Groq(api_key=self.groq_key)
            return client.chat.completions.create(
                model=settings.groq_vision_model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "OCR this trade document page. Plain text only."},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime};base64,{data}"},
                            },
                        ],
                    }
                ],
                temperature=0,
                max_tokens=2048,
            )

        completion = self._with_retries(call)
        text = (completion.choices[0].message.content or "").strip()
        return text, 0.75 if text else 0.0, settings.groq_vision_model

    def _heuristic_classify(self, text: str) -> tuple[str, float, str]:
        # Prefer title hits near the top so LC clause mentions on an invoice
        # don't steal the page label.
        head = (text or "")[:1200].lower()
        for label, needles in _HEURISTIC_RULES:
            if any(n in head for n in needles):
                return label, 0.75, "heuristic"
        found = self._heuristic_detect_all(text)
        if found:
            return found[0], 0.65, "heuristic"
        return "other", 0.4, "heuristic"

    def _heuristic_detect_all(self, text: str) -> list[str]:
        t = (text or "").lower()
        found: list[str] = []
        for label, needles in _HEURISTIC_RULES:
            if any(n in t for n in needles):
                found.append(label)
        return found

    def _heuristic_extract(self, doc_type: str, text: str) -> dict[str, Any]:
        import re

        fields: dict[str, Any] = {"doc_type": doc_type}
        inv = re.search(r"(?:invoice\s*(?:no|number|#)\s*[:.]?\s*)([A-Z0-9\-/]+)", text, re.I)
        if inv:
            fields["invoice_number"] = inv.group(1)
        amt = re.search(r"(?:total|amount|usd|inr)\s*[:.]?\s*([0-9,]+\.?[0-9]*)", text, re.I)
        if amt:
            fields["amount"] = amt.group(1).replace(",", "")
        date = re.search(r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})", text)
        if date:
            fields["date"] = date.group(1)
        bl = re.search(r"(?:b/?l|bill of lading)\s*(?:no|number)?\s*[:.]?\s*([A-Z0-9\-/]+)", text, re.I)
        if bl:
            fields["bl_number"] = bl.group(1)
        lc = re.search(r"(?:lc|l/c|documentary credit)\s*(?:no|number)?\s*[:.]?\s*([A-Z0-9\-/]+)", text, re.I)
        if lc:
            fields["lc_number"] = lc.group(1)
        return fields


def _useful_fields(fields: dict[str, Any]) -> bool:
    ignored = {"doc_type", "text_fingerprint"}
    return any(key not in ignored and value not in (None, "", [], {}) for key, value in fields.items())


llm_router = LLMRouter()