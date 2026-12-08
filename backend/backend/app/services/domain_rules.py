"""Domain LC rule packs + cross-document discrepancy checks.

Core UCP/ISBP-inspired checks are shared across domains.
Domain packs add required documents and compliance extras
(electronics: BIS/WPC; oil: Q&Q; engineering: NABL/ARAI).
"""

from __future__ import annotations

import re
import uuid
from typing import Any

CORE_CROSS_DOC_FIELDS = (
    "invoice_number",
    "amount",
    "currency",
    "seller",
    "buyer",
    "port_of_loading",
    "port_of_discharge",
    "vessel",
    "origin_country",
    "lc_number",
)

# Regulatory & standard documentary tolerance rules
# UCP 600 Art 30: ±10% for credit amount unless specified otherwise; Art 30(b): ±5% for quantity
# Laboratory & conformity tests: decimal tolerances per BIS / ASTM / ISO standards
DEFAULT_FIELD_TOLERANCES: dict[str, dict[str, Any]] = {
    "amount": {"type": "percent", "band": 10.0, "source": "UCP 600 Art 30 (±10%)"},
    "quantity": {"type": "percent", "band": 5.0, "source": "UCP 600 Art 30(b) (±5%)"},
    "net_weight": {"type": "percent", "band": 5.0, "source": "ISBP Standard Practice (±5%)"},
    "gross_weight": {"type": "percent", "band": 5.0, "source": "ISBP Standard Practice (±5%)"},
    "moisture_content": {"type": "absolute", "band": 0.5, "unit": "%", "source": "Regulatory / BIS Standard (±0.5%)"},
    "ash_content": {"type": "absolute", "band": 0.4, "unit": "%", "source": "Regulatory / BIS Standard (±0.4%)"},
    "purity": {"type": "absolute", "band": 0.2, "unit": "%", "source": "Conformity Spec (±0.2%)"},
    "density": {"type": "percent", "band": 1.0, "source": "Inspection Standard (±1.0%)"},
}


def parse_numeric_value(val: Any) -> float | None:
    """Extract numeric value from currency strings, quantities, percentages, or decimals."""
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    # Strip currency signs, commas, and common packaging prefixes
    cleaned = re.sub(r"[$€£¥₹,]", "", s)
    # Search for valid integer or float
    m = re.search(r"[-+]?\d*\.?\d+", cleaned)
    if m:
        try:
            return float(m.group(0))
        except (ValueError, TypeError):
            return None
    return None

# Default upload mode per doc type. See docs/features/DOC_PARTY_UPLOAD.md (UCP 600 / Incoterms 2020).
# shared = one file marks both seller+buyer cells; dual = separate seller/buyer uploads.
DOC_UPLOAD_DEFAULTS: dict[str, str] = {
    "letter_of_credit": "shared",
    "commercial_invoice": "dual",
    "packing_list": "dual",
    "bill_of_lading": "dual",
    "certificate_of_origin": "dual",
    "insurance": "dual",
    "bis_certificate": "dual",
    "wpc_eta": "dual",
    "test_certificate": "dual",
    "qq_certificate": "dual",
    "arai_type_approval": "dual",
    "other": "dual",
}


def default_upload_mode(doc_type: str) -> str:
    key = (doc_type or "").strip().lower()
    mode = DOC_UPLOAD_DEFAULTS.get(key, "dual")
    return mode if mode in {"shared", "dual"} else "dual"


DOMAIN_PACKS: dict[str, dict[str, Any]] = {
    "electronics": {
        "label": "Electronics LC pack",
        "summary": (
            "Core UCP/ISBP face checks plus India-corridor electronics compliance "
            "(BIS CRS, WPC/ETA, often CPCB EPR). Required presentation docs are checked first."
        ),
        "required_docs": [
            "commercial_invoice",
            "packing_list",
            "bill_of_lading",
            "certificate_of_origin",
            "insurance",
        ],
        "guidelines": [
            "Invoice, packing list, and BL amounts/quantities must be consistent on their face.",
            "Ports, vessel/voyage, and consignee/buyer names should not contradict across docs.",
            "Electronics packs often need BIS / WPC evidence when the LC (46A) requires them.",
            "HS codes on the invoice should align with goods description across the pack.",
        ],
        "extra_checks": ["bis_or_wpc_present"],
    },
    "engineering": {
        "label": "Engineering / mechanical LC pack",
        "summary": "Core UCP checks plus typical NABL/ARAI / conformity certificate expectations.",
        "required_docs": [
            "commercial_invoice",
            "packing_list",
            "bill_of_lading",
            "certificate_of_origin",
            "insurance",
        ],
        "guidelines": [
            "Core documentary consistency (amounts, names, ports) under UCP/ISBP practice.",
            "Engineering packs often attach test/conformity certificates referenced by the LC.",
        ],
        "extra_checks": [],
    },
    "oil": {
        "label": "Oil / commodity LC pack",
        "summary": "Core UCP checks; Q&Q / inspector certificates are domain extras (not physical cargo truth).",
        "required_docs": [
            "commercial_invoice",
            "bill_of_lading",
            "certificate_of_origin",
            "insurance",
        ],
        "guidelines": [
            "BL and invoice quantities/quality references must not conflict on their face.",
            "Inspector Q&Q certificates are documentary; banks do not inspect tanks.",
        ],
        "extra_checks": [],
    },
    "general": {
        "label": "General LC pack",
        "summary": "Shared UCP/ISBP-inspired cross-document consistency only.",
        "required_docs": [
            "commercial_invoice",
            "packing_list",
            "bill_of_lading",
        ],
        "guidelines": [
            "Compare key fields across documents presented under the same LC.",
            "Humans decide honor/refuse; this tool only flags mismatches.",
        ],
        "extra_checks": [],
    },
}


def get_rule_pack(domain: str) -> dict[str, Any]:
    key = (domain or "electronics").strip().lower()
    pack = DOMAIN_PACKS.get(key) or DOMAIN_PACKS["general"]
    return {
        "domain": key if key in DOMAIN_PACKS else "general",
        **pack,
        "core_fields_compared": list(CORE_CROSS_DOC_FIELDS),
    }


def pack_doc_types(pack) -> set[str]:
    """All document types this pack covers (single file or clubbed multi-type)."""
    types: set[str] = set()
    for label in getattr(pack, "detected_doc_types", None) or []:
        if label and label not in {"auto", "unknown", "clubbed"}:
            types.add(str(label))
    detected = getattr(pack, "detected_doc_type", None)
    if detected and detected not in {"auto", "unknown", "clubbed"}:
        types.add(str(detected))
    declared = getattr(pack, "declared_doc_type", None)
    if declared and declared not in {"auto", "unknown", "clubbed", ""}:
        types.add(str(declared))
    return types


def _pack_type(pack) -> str | None:
    types = pack_doc_types(pack)
    if not types:
        return None
    # Prefer non-other when choosing a primary label.
    for t in types:
        if t != "other":
            return t
    return next(iter(types), None)


def _effective_party(party: str | None) -> str:
    """Normalize pack party. shared covers both sides of the matrix."""
    p = (party or "single").strip().lower()
    if p in {"seller", "buyer", "shared"}:
        return p
    # Legacy untagged uploads → seller (beneficiary presentation).
    return "seller"


def build_doc_matrix(
    domain: str,
    packs: list,
    extra_required_docs: list[str] | None = None,
    extra_doc_rows: list[dict] | None = None,
    removed_doc_types: list[str] | None = None,
    discrepancies: list[dict] | None = None,
) -> list[dict[str, Any]]:
    """Seller/buyer checklist rows for the trade workbench table."""
    rule_pack = get_rule_pack(domain)
    removed = {str(x).strip().lower() for x in (removed_doc_types or []) if x}
    # LC is one shared instrument (UCP 600) — show as optional shared row first.
    ordered: list[str] = []
    required_set = set(rule_pack["required_docs"])
    if "letter_of_credit" not in ordered:
        ordered.append("letter_of_credit")
    for key in rule_pack["required_docs"]:
        if key not in ordered:
            ordered.append(key)
    row_meta: dict[str, dict[str, Any]] = {
        key: {
            "label": key.replace("_", " "),
            "upload_mode": default_upload_mode(key),
            "required": key in required_set,
        }
        for key in ordered
    }

    # Prefer structured extra rows; fall back to legacy string list.
    extras = list(extra_doc_rows or [])
    if not extras:
        for extra in extra_required_docs or []:
            extras.append({"doc_type": extra, "label": None, "upload_mode": None})

    for extra in extras:
        key = str(extra.get("doc_type") or "").strip().lower().replace(" ", "_")
        if not key or key in removed:
            continue
        mode = (extra.get("upload_mode") or default_upload_mode(key)).strip().lower()
        if mode not in {"shared", "dual"}:
            mode = default_upload_mode(key)
        label = (extra.get("label") or key.replace("_", " ")).strip()
        if key not in ordered:
            ordered.append(key)
        row_meta[key] = {
            "label": label,
            "upload_mode": mode,
            "required": key in required_set,
        }

    # Ignore clubbed parents that already spawned children — children drive the matrix.
    child_parents = {getattr(p, "parent_pack_id", None) for p in packs if getattr(p, "parent_pack_id", None)}
    usable = [p for p in packs if p.id not in child_parents]

    # Auto-surface types detected on packs (e.g. clubbed extras) even before trade row merge.
    for pack in usable:
        for key in pack_doc_types(pack):
            if key in removed or key in ordered:
                continue
            ordered.append(key)
            row_meta[key] = {
                "label": key.replace("_", " "),
                "upload_mode": default_upload_mode(key),
                "required": False,
            }

    ordered = [k for k in ordered if k not in removed]

    rows: list[dict[str, Any]] = []
    for doc_type in ordered:
        meta = row_meta.get(doc_type) or {
            "label": doc_type.replace("_", " "),
            "upload_mode": default_upload_mode(doc_type),
            "required": doc_type in required_set,
        }
        upload_mode = meta["upload_mode"]
        seller_id = None
        buyer_id = None
        shared_id = None
        for pack in usable:
            types = pack_doc_types(pack)
            if doc_type not in types:
                status = getattr(getattr(pack, "status", None), "value", None) or str(
                    getattr(pack, "status", "") or ""
                )
                if status not in {"uploaded", "queued", "preprocessing", "ocr", "extracting"}:
                    continue
                declared = (pack.declared_doc_type or "").lower()
                if declared != doc_type:
                    continue
            side = _effective_party(getattr(pack, "party", None))
            if side == "shared":
                shared_id = shared_id or pack.id
            elif side == "seller" and not seller_id:
                seller_id = pack.id
            elif side == "buyer" and not buyer_id:
                buyer_id = pack.id

        if shared_id:
            seller_id = seller_id or shared_id
            buyer_id = buyer_id or shared_id

        # Bilateral status detection
        comparison_status = None
        comparison_summary = None
        if shared_id and seller_id == buyer_id:
            comparison_status = "shared"
            comparison_summary = "Shared documentary credit"
        elif seller_id and buyer_id and seller_id != buyer_id:
            s_pack = next((p for p in usable if p.id == seller_id), None)
            b_pack = next((p for p in usable if p.id == buyer_id), None)
            s_hash = (getattr(s_pack, "sha256", None) or "").strip().lower()
            b_hash = (getattr(b_pack, "sha256", None) or "").strip().lower()

            if s_hash and b_hash and s_hash == b_hash:
                comparison_status = "match"
                comparison_summary = "Verified identical (SHA-256 match)"
            else:
                doc_findings = [
                    d
                    for d in (discrepancies or [])
                    if d.get("doc_type") == doc_type
                    or doc_type in str(d.get("left_doc") or "")
                    or doc_type in str(d.get("right_doc") or "")
                ]
                hard_f = next((d for d in doc_findings if d.get("code") == "HARD_MISMATCH"), None)
                tol_f = next((d for d in doc_findings if d.get("code") in {"TOLERANCE_FLAG", "SUSPICIOUS_CHANGE"}), None)

                if hard_f:
                    comparison_status = "hard_mismatch"
                    comparison_summary = f"Exceeds tolerance: {hard_f.get('field', 'discrepancy detected')}"
                elif tol_f:
                    comparison_status = "tolerance_flag"
                    comparison_summary = f"Within tolerance: {tol_f.get('field', 'variance within band')}"
                elif doc_findings and all(d.get("code") == "BILATERAL_MATCH" for d in doc_findings):
                    comparison_status = "match"
                    comparison_summary = "Verified field-by-field match"
                else:
                    comparison_status = "dual_uploaded"
                    comparison_summary = "Seller and Buyer copies presented"
        elif seller_id or buyer_id:
            comparison_status = "single_party"
            comparison_summary = "Awaiting counterparty presentation"

        rows.append(
            {
                "doc_type": doc_type,
                "label": meta["label"],
                "required": bool(meta["required"]),
                "upload_mode": upload_mode,
                "seller": bool(seller_id),
                "buyer": bool(buyer_id),
                "seller_pack_id": seller_id,
                "buyer_pack_id": buyer_id,
                "comparison_status": comparison_status,
                "comparison_summary": comparison_summary,
            }
        )
    return rows


def _field_map(pack) -> dict[str, str]:
    out: dict[str, str] = {}
    for field in pack.fields or []:
        if field.key == "line_items":
            continue
        if field.key not in out and field.value:
            out[field.key] = str(field.value).strip()
    return out


def compare_bilateral_packs(
    seller_pack,
    buyer_pack,
    doc_type: str,
    custom_tolerances: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Compare seller presentation copy against buyer/receiving working copy for the same doc type."""
    findings: list[dict[str, Any]] = []
    seller_hash = (getattr(seller_pack, "sha256", None) or "").strip().lower()
    buyer_hash = (getattr(buyer_pack, "sha256", None) or "").strip().lower()

    # 1. Byte-level comparison (fast path)
    if seller_hash and buyer_hash and seller_hash == buyer_hash:
        findings.append(
            {
                "id": str(uuid.uuid4()),
                "code": "BILATERAL_MATCH",
                "severity": "low",
                "field": "document_hash",
                "doc_type": doc_type,
                "left_doc": f"{doc_type} (seller)",
                "right_doc": f"{doc_type} (buyer)",
                "left_value": f"SHA-256:{seller_hash[:12]}...",
                "right_value": f"SHA-256:{buyer_hash[:12]}...",
                "message": f"Seller copy and Buyer copy of '{doc_type}' are byte-identical (SHA-256 match).",
                "status": "resolved",
                "acknowledged_by_buyer": True,
                "acknowledged_by_seller": True,
            }
        )
        return findings

    # 2. Field-level comparison
    tolerances = {**DEFAULT_FIELD_TOLERANCES, **(custom_tolerances or {})}
    s_map = _field_map(seller_pack)
    b_map = _field_map(buyer_pack)
    all_keys = set(s_map.keys()) | set(b_map.keys())

    for k in sorted(all_keys):
        s_val = s_map.get(k)
        b_val = b_map.get(k)

        if not s_val or not b_val:
            findings.append(
                {
                    "id": str(uuid.uuid4()),
                    "code": "FIELD_MISMATCH",
                    "severity": "medium",
                    "field": k,
                    "doc_type": doc_type,
                    "left_doc": f"{doc_type} (seller)",
                    "right_doc": f"{doc_type} (buyer)",
                    "left_value": s_val or "(missing in seller pack)",
                    "right_value": b_val or "(missing in buyer pack)",
                    "message": f"Field '{k}' was extracted on one side only for {doc_type}.",
                    "status": "open",
                    "acknowledged_by_buyer": False,
                    "acknowledged_by_seller": False,
                }
            )
            continue

        if s_val.strip().lower() == b_val.strip().lower():
            continue

        num_s = parse_numeric_value(s_val)
        num_b = parse_numeric_value(b_val)
        tol_config = tolerances.get(k)

        if num_s is not None and num_b is not None and tol_config:
            diff = abs(num_s - num_b)
            base = abs(num_s) if abs(num_s) > 0 else (abs(num_b) if abs(num_b) > 0 else 1.0)
            tol_type = tol_config.get("type", "percent")
            band = float(tol_config.get("band", 0.0))
            source = tol_config.get("source", "Configured tolerance")

            if tol_type == "percent":
                diff_metric = (diff / base * 100.0) if base > 0 else 0.0
                is_within = diff_metric <= band
                metric_str = f"{diff_metric:.2f}%"
                is_suspicious = (0.90 * band <= diff_metric <= band) and diff_metric > 0
            else:
                is_within = diff <= band
                metric_str = f"{diff:.4f} {tol_config.get('unit', '')}".strip()
                is_suspicious = (0.90 * band <= diff <= band) and diff > 0

            if is_within:
                findings.append(
                    {
                        "id": str(uuid.uuid4()),
                        "code": "TOLERANCE_FLAG",
                        "severity": "medium",
                        "field": k,
                        "doc_type": doc_type,
                        "left_doc": f"{doc_type} (seller)",
                        "right_doc": f"{doc_type} (buyer)",
                        "left_value": s_val,
                        "right_value": b_val,
                        "diff_value": metric_str,
                        "tolerance_source": source,
                        "message": (
                            f"Field '{k}' difference ({metric_str}) is within allowed regulatory tolerance "
                            f"({source}). Both banks should review and confirm."
                        ),
                        "status": "open",
                        "acknowledged_by_buyer": False,
                        "acknowledged_by_seller": False,
                    }
                )
            else:
                findings.append(
                    {
                        "id": str(uuid.uuid4()),
                        "code": "HARD_MISMATCH",
                        "severity": "high",
                        "field": k,
                        "doc_type": doc_type,
                        "left_doc": f"{doc_type} (seller)",
                        "right_doc": f"{doc_type} (buyer)",
                        "left_value": s_val,
                        "right_value": b_val,
                        "diff_value": metric_str,
                        "tolerance_source": source,
                        "message": (
                            f"Field '{k}' difference ({metric_str}) exceeds allowed tolerance ({source}). "
                            f"Seller: '{s_val}' vs Buyer: '{b_val}'. Attestation blocked until resolved."
                        ),
                        "status": "open",
                        "acknowledged_by_buyer": False,
                        "acknowledged_by_seller": False,
                    }
                )

            if is_suspicious:
                findings.append(
                    {
                        "id": str(uuid.uuid4()),
                        "code": "SUSPICIOUS_CHANGE",
                        "severity": "high",
                        "field": k,
                        "doc_type": doc_type,
                        "left_doc": f"{doc_type} (seller)",
                        "right_doc": f"{doc_type} (buyer)",
                        "left_value": s_val,
                        "right_value": b_val,
                        "diff_value": metric_str,
                        "tolerance_source": source,
                        "message": (
                            f"Suspicious boundary variance on '{k}': difference of {metric_str} is within 90-100% "
                            f"of tolerance threshold ({source}). Flagged for potential deliberate manipulation."
                        ),
                        "status": "open",
                        "acknowledged_by_buyer": False,
                        "acknowledged_by_seller": False,
                    }
                )
        else:
            findings.append(
                {
                    "id": str(uuid.uuid4()),
                    "code": "HARD_MISMATCH",
                    "severity": "high" if k in {"amount", "invoice_number", "lc_number", "vessel"} else "medium",
                    "field": k,
                    "doc_type": doc_type,
                    "left_doc": f"{doc_type} (seller)",
                    "right_doc": f"{doc_type} (buyer)",
                    "left_value": s_val,
                    "right_value": b_val,
                    "message": f"Field '{k}' mismatch between Seller copy ('{s_val}') and Buyer copy ('{b_val}').",
                    "status": "open",
                    "acknowledged_by_buyer": False,
                    "acknowledged_by_seller": False,
                }
            )

    return findings


def run_trade_discrepancies(
    domain: str,
    packs: list,
    custom_tolerances: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Deterministic checks. Returns list of discrepancy dicts."""
    rule_pack = get_rule_pack(domain)
    findings: list[dict[str, Any]] = []

    present: set[str] = set()
    for p in packs:
        present |= pack_doc_types(p)
    for required in rule_pack["required_docs"]:
        if required not in present:
            findings.append(
                {
                    "id": str(uuid.uuid4()),
                    "code": "MISSING_DOC",
                    "severity": "high",
                    "field": required,
                    "left_doc": None,
                    "right_doc": None,
                    "left_value": None,
                    "right_value": None,
                    "message": f"Required document type '{required}' not found in this {rule_pack['label']}.",
                    "status": "open",
                    "acknowledged_by_buyer": False,
                    "acknowledged_by_seller": False,
                }
            )

    typed = [(p, _pack_type(p), _field_map(p)) for p in packs]
    typed = [(p, t, m) for p, t, m in typed if t]

    for field in CORE_CROSS_DOC_FIELDS:
        values: list[tuple[str, str, str]] = []
        for pack, doc_type, fmap in typed:
            if field in fmap:
                values.append((pack.id, doc_type, fmap[field]))
        if len(values) < 2:
            continue
        normalized = {(doc_type, val.lower()) for _, doc_type, val in values}
        unique_vals = {v for _, v in normalized}
        if len(unique_vals) > 1:
            left = values[0]
            right = next(v for v in values if v[2].lower() != left[2].lower())
            findings.append(
                {
                    "id": str(uuid.uuid4()),
                    "code": "FIELD_MISMATCH",
                    "severity": "high" if field in {"amount", "invoice_number", "lc_number"} else "medium",
                    "field": field,
                    "left_doc": left[1],
                    "right_doc": right[1],
                    "left_value": left[2],
                    "right_value": right[2],
                    "message": f"'{field}' differs across documents ({left[1]} vs {right[1]}).",
                    "status": "open",
                    "acknowledged_by_buyer": False,
                    "acknowledged_by_seller": False,
                }
            )

    # Bilateral comparison between Seller and Buyer presentations for the same doc type
    for doc_type in present:
        seller_pack = next(
            (p for p in packs if _effective_party(getattr(p, "party", None)) == "seller" and doc_type in pack_doc_types(p)),
            None,
        )
        buyer_pack = next(
            (p for p in packs if _effective_party(getattr(p, "party", None)) == "buyer" and doc_type in pack_doc_types(p)),
            None,
        )
        if seller_pack and buyer_pack and seller_pack.id != buyer_pack.id:
            bilateral_findings = compare_bilateral_packs(
                seller_pack, buyer_pack, doc_type, custom_tolerances=custom_tolerances
            )
            findings.extend(bilateral_findings)

    if "bis_or_wpc_present" in rule_pack.get("extra_checks", []):
        if "bis_certificate" not in present and "wpc_eta" not in present:
            findings.append(
                {
                    "id": str(uuid.uuid4()),
                    "code": "DOMAIN_COMPLIANCE",
                    "severity": "medium",
                    "field": "bis_certificate|wpc_eta",
                    "left_doc": None,
                    "right_doc": None,
                    "left_value": None,
                    "right_value": None,
                    "message": "Electronics pack: no BIS or WPC/ETA document detected. Confirm LC 46A requirements.",
                    "status": "open",
                    "acknowledged_by_buyer": False,
                    "acknowledged_by_seller": False,
                }
            )

    return findings
