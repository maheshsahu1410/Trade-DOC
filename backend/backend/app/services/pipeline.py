from __future__ import annotations

import hashlib
import json
import logging
import shutil
from pathlib import Path

from app.core.config import settings
from app.core.store import Store
from app.models.entities import (
    DocType,
    DocumentPage,
    ExtractedField,
    PackStatus,
    PageStatus,
    TradePack,
    new_id,
    utcnow,
)
from app.services.domain_rules import default_upload_mode, get_rule_pack
from app.services.llm_router import llm_router
from app.services.ocr import run_ocr

logger = logging.getLogger(__name__)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _page_segments(page_rows: list[DocumentPage]) -> list[tuple[str, list[DocumentPage]]]:
    """Group consecutive pages that share the same detected doc type."""
    segments: list[tuple[str, list[DocumentPage]]] = []
    for page in page_rows:
        label = page.doc_type.value if page.doc_type else "other"
        if not segments or segments[-1][0] != label:
            segments.append((label, [page]))
        else:
            segments[-1][1].append(page)
    return segments


def _materialize_clubbed_children(store: Store, pack: TradePack, page_rows: list[DocumentPage]) -> None:
    """Split a clubbed PDF into one child pack per contiguous doc-type segment."""
    segments = _page_segments(page_rows)
    if len(segments) <= 1:
        return

    src = Path(pack.storage_path) if pack.storage_path else None
    if not src or not src.exists() or src.suffix.lower() != ".pdf":
        return

    try:
        import pymupdf
    except ImportError:
        logger.warning("PyMuPDF unavailable — clubbed PDF not split into child packs")
        return

    try:
        doc = pymupdf.open(src)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not open clubbed PDF for split: %s", exc)
        return

    page_id_set = {p.id for p in page_rows}
    try:
        for dtype, pages in segments:
            if dtype in {"other", "unknown", ""}:
                continue
            page_numbers = [p.page_number for p in pages]  # 1-based
            child = TradePack(
                filename=f"{src.stem}_{dtype}.pdf",
                organization_id=pack.organization_id,
                created_by_user_id=pack.created_by_user_id,
                domain=pack.domain,
                status=PackStatus.needs_review,
                declared_doc_type=dtype,
                detected_doc_type=dtype,
                detected_doc_types=[dtype],
                party=pack.party,
                deal_id=pack.deal_id,
                trade_id=pack.trade_id,
                parent_pack_id=pack.id,
                is_clubbed=False,
                page_count=len(pages),
                progress_message=f"Split from clubbed pack · {dtype.replace('_', ' ')}",
            )
            dest_dir = settings.upload_dir / (pack.organization_id or "org") / child.id
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / child.filename
            child_doc = pymupdf.open()
            for num in page_numbers:
                child_doc.insert_pdf(doc, from_page=num - 1, to_page=num - 1)
            child_doc.save(dest)
            child_doc.close()
            child.storage_path = str(dest)
            child.sha256 = sha256_file(dest)

            # Remap pages + fields belonging to this segment onto the child.
            id_map: dict[str, str] = {}
            for page in pages:
                new_page = DocumentPage(
                    id=new_id(),
                    pack_id=child.id,
                    page_number=page.page_number,
                    image_path=page.image_path,
                    ocr_text=page.ocr_text,
                    ocr_confidence=page.ocr_confidence,
                    ocr_engine=page.ocr_engine,
                    doc_type=page.doc_type,
                    status=page.status,
                )
                id_map[page.id] = new_page.id
                child.pages.append(new_page)
            for field in pack.fields:
                if field.page_id and field.page_id in id_map:
                    child.fields.append(
                        ExtractedField(
                            id=new_id(),
                            pack_id=child.id,
                            page_id=id_map[field.page_id],
                            key=field.key,
                            value=field.value,
                            confidence=field.confidence,
                            source_model=field.source_model,
                            needs_review=field.needs_review,
                        )
                    )
                elif not field.page_id and field.key:
                    # Keep header-ish fields without page on first segment only.
                    if pages is segments[0][1]:
                        child.fields.append(
                            ExtractedField(
                                id=new_id(),
                                pack_id=child.id,
                                page_id=None,
                                key=field.key,
                                value=field.value,
                                confidence=field.confidence,
                                source_model=field.source_model,
                                needs_review=field.needs_review,
                            )
                        )

            field_payload = [
                {"key": f.key, "value": f.value, "page_id": f.page_id}
                for f in sorted(child.fields, key=lambda x: (x.key, x.page_id or ""))
            ]
            child.result_hash = sha256_text(json.dumps(field_payload, sort_keys=True))
            child.updated_at = utcnow()
            store.insert_pack(child)
            logger.info(
                "Clubbed split: parent=%s child=%s type=%s pages=%s",
                pack.id,
                child.id,
                dtype,
                page_numbers,
            )
    finally:
        doc.close()
        _ = page_id_set  # kept for clarity / future filtering


def merge_detected_types_into_trade(store: Store, pack: TradePack) -> None:
    """Add checklist rows for types found in a clubbed (or multi-type) pack."""
    if not pack.trade_id:
        return
    trade = store.get_trade(pack.trade_id)
    if not trade or trade.organization_id != pack.organization_id:
        return

    detected = [
        t
        for t in (pack.detected_doc_types or [])
        if t and t not in {"", "unknown", "clubbed"}
    ]
    if not detected:
        return

    rule = get_rule_pack(trade.domain)
    removed = set(trade.removed_doc_types or [])
    rows = list(trade.extra_doc_rows or [])
    existing = (
        set(rule["required_docs"])
        | {"letter_of_credit"}
        | {str(r.get("doc_type")) for r in rows}
        | set(trade.extra_required_docs or [])
    )
    changed = False
    restored: list[str] = []
    for dtype in detected:
        if dtype in removed:
            removed.discard(dtype)
            restored.append(dtype)
            changed = True
        if dtype in existing and dtype not in restored:
            continue
        if dtype not in existing:
            rows.append(
                {
                    "doc_type": dtype,
                    "label": dtype.replace("_", " "),
                    "upload_mode": default_upload_mode(dtype),
                    "source": "clubbed_detect",
                }
            )
            existing.add(dtype)
            changed = True

    if not changed:
        return

    extras = list(trade.extra_required_docs or [])
    for row in rows:
        key = row.get("doc_type")
        if key and key not in extras:
            extras.append(key)
    trade.extra_doc_rows = rows
    trade.extra_required_docs = extras
    trade.removed_doc_types = sorted(removed)
    store.save_trade(trade)
    logger.info("Merged clubbed types into trade=%s detected=%s", trade.id, detected)


def _as_field_text(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    text = str(value).strip()
    return text or None


def append_extracted_field(pack, page, key, value, confidence, source_model, needs_review) -> None:
    """Keep one header value per key. Goods rows from later pages are appended."""
    if key == "line_items":
        incoming = value if isinstance(value, list) else None
        if incoming is None and isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                parsed = None
            incoming = parsed if isinstance(parsed, list) else None
        if not incoming:
            return
        existing = next((field for field in pack.fields if field.key == "line_items"), None)
        if existing is not None:
            try:
                current = json.loads(existing.value or "[]")
            except json.JSONDecodeError:
                current = []
            if not isinstance(current, list):
                current = []
            current.extend(incoming)
            existing.value = json.dumps(current, ensure_ascii=False)
            return
        value = incoming

    text = _as_field_text(value)
    if text is None:
        return
    if key != "line_items" and any(field.key == key for field in pack.fields):
        return
    pack.fields.append(
        ExtractedField(
            pack_id=pack.id,
            page_id=page.id,
            key=key,
            value=text,
            confidence=confidence,
            source_model=source_model,
            needs_review=needs_review,
        )
    )


def _set_progress(
    store: Store,
    pack: TradePack,
    *,
    stage: str,
    current: int,
    total: int,
    message: str,
) -> None:
    pack.progress_stage = stage
    pack.progress_current = current
    pack.progress_total = total
    pack.progress_message = message
    store.save_pack(pack)


def _clear_progress(pack: TradePack) -> None:
    pack.progress_stage = None
    pack.progress_current = 0
    pack.progress_total = 0
    pack.progress_message = None


def _html_to_text_sections(html_path: Path) -> list[str]:
    """Split an HTML dossier into plain-text sections (by heading / page markers)."""
    import re
    from html import unescape

    raw = html_path.read_text(encoding="utf-8", errors="ignore")
    marked = re.sub(
        r"(?i)<h([1-3])[^>]*>",
        lambda m: f"\n\n===HEAD{m.group(1)}=== ",
        raw,
    )
    marked = re.sub(r"(?i)<(br|/p|/div|/tr|/li|hr)\b[^>]*>", "\n", marked)
    plain = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", marked)
    plain = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", plain)
    plain = re.sub(r"(?s)<[^>]+>", " ", plain)
    plain = unescape(plain)
    plain = re.sub(r"[ \t]+", " ", plain)
    plain = re.sub(r"\n{3,}", "\n\n", plain).strip()
    if not plain:
        return []

    chunks = re.split(r"\n\s*===HEAD[1-3]===\s*", plain)
    sections = [c.strip() for c in chunks if c and len(c.strip()) > 40]
    if len(sections) >= 2:
        return sections[: settings.max_pages_per_pack]

    window = 2500
    if len(plain) <= window:
        return [plain]
    out: list[str] = []
    start = 0
    while start < len(plain) and len(out) < settings.max_pages_per_pack:
        end = min(len(plain), start + window)
        out.append(plain[start:end].strip())
        start = max(end - 200, start + 1)
        if end >= len(plain):
            break
    return [s for s in out if s]


def _pdf_to_images(pdf_path: Path, out_dir: Path) -> list[Path]:
    """Rasterize PDF pages to PNG. Prefer PyMuPDF (no Poppler); then pdf2image."""
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = pdf_path.suffix.lower()

    # Already an image upload — copy as single page.
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}:
        dest = out_dir / "page_001.png"
        if suffix != ".png":
            from PIL import Image

            Image.open(pdf_path).convert("RGB").save(dest, "PNG")
        else:
            shutil.copy(pdf_path, dest)
        return [dest]

    errors: list[str] = []

    # 1) PyMuPDF — bundled native libs, works on Windows without Poppler.
    try:
        import pymupdf

        doc = pymupdf.open(pdf_path)
        try:
            if doc.page_count < 1:
                raise ValueError("PDF has zero pages")
            if doc.page_count > settings.max_pages_per_pack:
                raise ValueError(
                    f"This PDF has {doc.page_count} pages; max is {settings.max_pages_per_pack}. "
                    "Split the pack into smaller PDFs under the same Trade "
                    "(do not upload 1000+ pages as one file)."
                )
            paths: list[Path] = []
            # ~200 dpi
            zoom = 200 / 72
            matrix = pymupdf.Matrix(zoom, zoom)
            for i in range(doc.page_count):
                page = doc.load_page(i)
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                dest = out_dir / f"page_{i + 1:03d}.png"
                pix.save(str(dest))
                paths.append(dest)
        finally:
            doc.close()
        logger.info("Rasterized %s page(s) via PyMuPDF from %s", len(paths), pdf_path.name)
        return paths
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        errors.append(f"pymupdf: {exc}")
        logger.warning("PyMuPDF rasterize failed: %s", exc)

    # 2) pdf2image + Poppler (common on Linux / when Poppler is on PATH).
    try:
        from pdf2image import convert_from_path

        images = convert_from_path(str(pdf_path), dpi=200)
        if not images:
            raise ValueError("pdf2image returned no pages")
        if len(images) > settings.max_pages_per_pack:
            raise ValueError(
                f"This PDF has {len(images)} pages; max is {settings.max_pages_per_pack}. "
                "Split the pack into smaller PDFs under the same Trade "
                "(do not upload 1000+ pages as one file)."
            )
        paths = []
        for i, img in enumerate(images, start=1):
            p = out_dir / f"page_{i:03d}.png"
            img.save(p, "PNG")
            paths.append(p)
        logger.info("Rasterized %s page(s) via pdf2image from %s", len(paths), pdf_path.name)
        return paths
    except ValueError:
        raise
    except Exception as exc:  # noqa: BLE001
        errors.append(f"pdf2image: {exc}")
        logger.warning("pdf2image failed: %s", exc)

    detail = "; ".join(errors) or "unknown"
    raise RuntimeError(
        "Could not rasterize PDF into page images. "
        "Install PyMuPDF (`pip install pymupdf`) or Poppler for pdf2image. "
        f"Details: {detail}"
    )


def process_pack(store: Store, pack_id: str) -> TradePack:
    pack = store.get_pack(pack_id)
    if not pack:
        raise ValueError(f"Pack {pack_id} not found")

    try:
        pack.status = PackStatus.preprocessing
        src = Path(pack.storage_path)
        is_html = src.suffix.lower() in {".html", ".htm"}
        _set_progress(
            store,
            pack,
            stage="preprocessing",
            current=0,
            total=0,
            message="Parsing HTML dossier…" if is_html else "Rasterizing PDF pages…",
        )

        pack_dir = settings.ocr_dir / pack.id
        if pack_dir.exists():
            shutil.rmtree(pack_dir)
        pack_dir.mkdir(parents=True, exist_ok=True)

        page_rows: list[DocumentPage] = []
        pack.pages.clear()
        pack.fields.clear()

        if is_html:
            sections = _html_to_text_sections(src)
            if not sections:
                raise ValueError("HTML pack produced no readable text sections")
            pack.page_count = len(sections)
            if pack.page_count > settings.max_pages_per_pack:
                raise ValueError(
                    f"This HTML pack has {pack.page_count} sections; max is {settings.max_pages_per_pack}."
                )
            store.save_pack(pack)
            total = len(sections)
            pack.status = PackStatus.ocr
            _set_progress(
                store,
                pack,
                stage="ocr",
                current=0,
                total=total,
                message=f"Classifying {total} HTML section(s)…",
            )
            for idx, text in enumerate(sections, start=1):
                _set_progress(
                    store,
                    pack,
                    stage="ocr",
                    current=idx,
                    total=total,
                    message=f"Classifying HTML section {idx} of {total}…",
                )
                text_path = pack_dir / f"page_{idx:03d}.txt"
                text_path.write_text(text, encoding="utf-8")
                doc_type_str, _, _ = llm_router.classify_document(text)
                try:
                    doc_type = DocType(doc_type_str)
                except ValueError:
                    doc_type = DocType.other
                page = DocumentPage(
                    pack_id=pack.id,
                    page_number=idx,
                    image_path=str(text_path),
                    ocr_text=text,
                    ocr_confidence=0.95,
                    doc_type=doc_type,
                    status=PageStatus.ocr_done,
                    ocr_engine="html",
                )
                pack.pages.append(page)
                page_rows.append(page)
                store.save_pack(pack)
        else:
            # Reject oversized PDFs before rasterizing when page count is cheap to read.
            if src.suffix.lower() == ".pdf":
                try:
                    import pymupdf

                    probe = pymupdf.open(src)
                    try:
                        n = int(probe.page_count)
                    finally:
                        probe.close()
                    if n > settings.max_pages_per_pack:
                        raise ValueError(
                            f"This PDF has {n} pages; max is {settings.max_pages_per_pack}. "
                            "Split the pack into smaller PDFs under the same Trade "
                            "(do not upload 1000+ pages as one file)."
                        )
                except ValueError:
                    raise
                except Exception:  # noqa: BLE001
                    pass

            page_paths = _pdf_to_images(src, pack_dir)
            pack.page_count = len(page_paths)
            if pack.page_count > settings.max_pages_per_pack:
                raise ValueError(
                    f"This PDF has {pack.page_count} pages; max is {settings.max_pages_per_pack}. "
                    "Split the pack into smaller PDFs under the same Trade (do not upload 1000+ pages as one file)."
                )
            store.save_pack(pack)

            total = len(page_paths)
            pack.status = PackStatus.ocr
            _set_progress(
                store,
                pack,
                stage="ocr",
                current=0,
                total=total,
                message=f"Starting OCR on {total} page(s)…",
            )

            vision_used = 0
            native_texts: list[str] = []
            if src.suffix.lower() == ".pdf":
                try:
                    import pymupdf

                    native_doc = pymupdf.open(src)
                    try:
                        for i in range(min(native_doc.page_count, len(page_paths))):
                            native_texts.append(native_doc.load_page(i).get_text("text") or "")
                    finally:
                        native_doc.close()
                except Exception:  # noqa: BLE001
                    native_texts = []

            for idx, img_path in enumerate(page_paths, start=1):
                _set_progress(
                    store,
                    pack,
                    stage="ocr",
                    current=idx,
                    total=total,
                    message=f"OCR page {idx} of {total}…",
                )
                native = native_texts[idx - 1] if idx - 1 < len(native_texts) else ""
                if len(native.strip()) > 40:
                    text, conf, engine = native, 0.95, "pdf_text"
                    status = PageStatus.ocr_done
                elif (
                    getattr(settings, "ocr_primary_engine", "gemini") == "gemini"
                    and llm_router.gemini_enabled
                    and vision_used < settings.max_vision_pages_per_pack
                ):
                    _set_progress(
                        store,
                        pack,
                        stage="ocr",
                        current=idx,
                        total=total,
                        message=f"Gemini Vision OCR page {idx} of {total}…",
                    )
                    v_text, v_conf, v_engine = llm_router.vision_ocr(str(img_path))
                    if v_text and len(v_text.strip()) >= 20:
                        text = v_text
                        conf = v_conf
                        engine = v_engine
                        status = PageStatus.vision_fallback
                        vision_used += 1
                    else:
                        text, conf, engine = run_ocr(str(img_path))
                        status = PageStatus.ocr_done
                else:
                    text, conf, engine = run_ocr(str(img_path))
                    status = PageStatus.ocr_done

                needs_vision = (
                    vision_used < settings.max_vision_pages_per_pack
                    and (
                        conf < settings.ocr_confidence_threshold
                        or len((text or "").strip()) < 40
                        or engine == "stub"
                        or (text or "").startswith("[stub OCR")
                    )
                )
                if needs_vision:
                    _set_progress(
                        store,
                        pack,
                        stage="ocr",
                        current=idx,
                        total=total,
                        message=f"Vision OCR page {idx} of {total}…",
                    )
                    v_text, v_conf, v_engine = llm_router.vision_ocr(str(img_path))
                    if v_text and len(v_text.strip()) > len((text or "").strip()):
                        text = v_text
                        conf = v_conf
                        engine = v_engine if engine == "stub" else f"{engine}+{v_engine}"
                        status = PageStatus.vision_fallback
                        vision_used += 1

                doc_type_str, _, _ = llm_router.classify_document(text or "")
                try:
                    doc_type = DocType(doc_type_str)
                except ValueError:
                    doc_type = DocType.other

                page = DocumentPage(
                    pack_id=pack.id,
                    page_number=idx,
                    image_path=str(img_path),
                    ocr_text=text,
                    ocr_confidence=conf,
                    doc_type=doc_type,
                    status=status,
                    ocr_engine=engine,
                )
                pack.pages.append(page)
                page_rows.append(page)
                store.save_pack(pack)

        total = len(page_rows)
        pack.status = PackStatus.extracting
        _set_progress(
            store,
            pack,
            stage="extract",
            current=0,
            total=total,
            message="Extracting structured fields…",
        )

        # Extract per page; merge fields
        for i, page in enumerate(page_rows, start=1):
            _set_progress(
                store,
                pack,
                stage="extract",
                current=i,
                total=total,
                message=f"Extracting fields page {i} of {total}…",
            )
            fields, model = llm_router.extract_fields(
                (
                    pack.declared_doc_type
                    if pack.declared_doc_type not in {None, "", "auto", "unknown"}
                    else page.doc_type.value
                ),
                page.ocr_text or "",
            )
            for key, value in fields.items():
                if key in {"doc_type", "text_fingerprint"}:
                    continue
                # LLM hits are high confidence. Heuristic regex hits stay in the review queue.
                # Also flag fields taken from a low-confidence page read.
                conf = 0.9 if model != "heuristic" else 0.55
                page_conf = page.ocr_confidence if page.ocr_confidence is not None else 1.0
                needs = model == "heuristic" or page_conf < settings.ocr_confidence_threshold
                append_extracted_field(pack, page, key, value, conf, model, needs)
            store.save_pack(pack)

        # Result hash over ordered fields
        field_payload = [
            {"key": f.key, "value": f.value, "page_id": f.page_id}
            for f in sorted(pack.fields, key=lambda x: (x.key, x.page_id or ""))
        ]
        pack.result_hash = sha256_text(json.dumps(field_payload, sort_keys=True))

        # Majority page type becomes detected pack type; flag mismatch vs user declaration.
        type_votes: dict[str, int] = {}
        for page in page_rows:
            label = page.doc_type.value if page.doc_type else "other"
            type_votes[label] = type_votes.get(label, 0) + 1
        if type_votes:
            pack.detected_doc_type = max(type_votes.items(), key=lambda item: item[1])[0]

        if pack.is_clubbed:
            ordered_types: list[str] = []
            for page in page_rows:
                label = page.doc_type.value if page.doc_type else "other"
                if label not in ordered_types and label not in {"", "unknown"}:
                    ordered_types.append(label)
            # Full-pack multi-label pass catches types OCR/page-majority missed
            # (esp. HTML dossiers and TOC-heavy clubbed PDFs).
            full_text = "\n\n".join((p.ocr_text or "") for p in page_rows)
            for label in llm_router.detect_all_doc_types(full_text):
                if label not in ordered_types and label not in {"", "unknown", "other"}:
                    ordered_types.append(label)
            pack.detected_doc_types = [t for t in ordered_types if t != "other"] or ordered_types
            if len(pack.detected_doc_types) > 1:
                pack.detected_doc_type = "clubbed"
            elif pack.detected_doc_types:
                pack.detected_doc_type = pack.detected_doc_types[0]
            pack.doc_type_mismatch = False
            _materialize_clubbed_children(store, pack, page_rows)
            merge_detected_types_into_trade(store, pack)
        else:
            declared = (pack.declared_doc_type or "auto").lower()
            pack.doc_type_mismatch = bool(
                declared not in {"", "auto", "unknown"}
                and pack.detected_doc_type
                and declared != pack.detected_doc_type
            )
            if pack.doc_type_mismatch:
                for field in pack.fields:
                    if field.key in {"invoice_number", "date", "seller", "buyer", "amount"}:
                        field.needs_review = True
            if pack.detected_doc_type:
                pack.detected_doc_types = [pack.detected_doc_type]

        pack.status = PackStatus.needs_review
        pack.error_message = None
        _clear_progress(pack)
        if pack.is_clubbed:
            found = ", ".join(t.replace("_", " ") for t in pack.detected_doc_types) or "none"
            pack.progress_message = f"Clubbed PDF OCR complete — detected: {found}"
        elif pack.doc_type_mismatch:
            declared = (pack.declared_doc_type or "auto").lower()
            pack.progress_message = (
                f"OCR complete — declared {declared} but detected {pack.detected_doc_type}; review required"
            )
        else:
            pack.progress_message = "OCR complete — ready for review"
        store.save_pack(pack)
        return pack

    except Exception as exc:  # noqa: BLE001
        logger.exception("process_pack failed")
        pack.status = PackStatus.failed
        pack.error_message = str(exc)
        _clear_progress(pack)
        pack.progress_message = f"Failed: {exc}"
        store.save_pack(pack)
        raise
