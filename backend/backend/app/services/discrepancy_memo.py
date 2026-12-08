"""Build a downloadable discrepancy memo (.docx) for a Trade."""

from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
from typing import Any


def build_discrepancy_memo_docx(
    *,
    trade_name: str,
    trade_id: str,
    domain: str,
    findings: list[dict[str, Any]],
    rule_pack: dict[str, Any] | None = None,
) -> bytes:
    try:
        from docx import Document
        from docx.shared import Pt
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("python-docx is required: pip install python-docx") from exc

    doc = Document()
    title = doc.add_heading("TradeDoc — Discrepancy Memo", level=1)
    title.runs[0].font.size = Pt(18)

    meta = doc.add_paragraph()
    meta.add_run(f"Trade: ").bold = True
    meta.add_run(trade_name)
    meta2 = doc.add_paragraph()
    meta2.add_run(f"Trade ID: ").bold = True
    meta2.add_run(trade_id)
    meta3 = doc.add_paragraph()
    meta3.add_run(f"Domain: ").bold = True
    meta3.add_run(domain)
    meta4 = doc.add_paragraph()
    meta4.add_run(f"Generated (UTC): ").bold = True
    meta4.add_run(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"))

    if rule_pack:
        doc.add_heading("Rule pack", level=2)
        doc.add_paragraph(rule_pack.get("label") or domain)
        if rule_pack.get("summary"):
            doc.add_paragraph(rule_pack["summary"])
        for g in rule_pack.get("guidelines") or []:
            doc.add_paragraph(g, style="List Bullet")

    doc.add_heading(f"Findings ({len(findings)})", level=2)
    if not findings:
        doc.add_paragraph("No discrepancies recorded. Run checks on the trade, or findings were empty.")
    else:
        for i, f in enumerate(findings, start=1):
            head = doc.add_paragraph()
            head.add_run(f"{i}. {f.get('code') or 'FINDING'}").bold = True
            head.add_run(f"  [{f.get('severity') or 'n/a'}]")
            doc.add_paragraph(f.get("message") or "")
            if f.get("field"):
                doc.add_paragraph(f"Field: {f.get('field')}")
            if f.get("tolerance_source"):
                doc.add_paragraph(f"Tolerance Standard: {f.get('tolerance_source')}")
            if f.get("diff_value"):
                doc.add_paragraph(f"Variance Measured: {f.get('diff_value')}")
            if f.get("left_value") and f.get("right_value"):
                doc.add_paragraph(
                    f"{f.get('left_doc')}: {f.get('left_value')}  vs  "
                    f"{f.get('right_doc')}: {f.get('right_value')}"
                )
            buyer_ack = "Rejected" if f.get("rejected_by_buyer") else ("Yes" if f.get("acknowledged_by_buyer") else "Pending")
            seller_ack = "Rejected" if f.get("rejected_by_seller") else ("Yes" if f.get("acknowledged_by_seller") else "Pending")
            doc.add_paragraph(f"Bank Acknowledgments — Buyer Bank: {buyer_ack} | Seller Bank: {seller_ack}")

    doc.add_paragraph()
    footer = doc.add_paragraph()
    footer.add_run(
        "This memo is system-generated for review. Human examiners decide honor/refuse under UCP practice."
    ).italic = True

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
