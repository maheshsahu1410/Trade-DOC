"""Smoke tests for OCR pipeline heuristics (no external APIs)."""

from pathlib import Path

from app.services.llm_router import LLMRouter
from app.services.pipeline import _html_to_text_sections, sha256_text


def test_heuristic_invoice_classify():
    router = LLMRouter()
    router._groq_keys = []
    router.gemini_key = None
    label, conf, src = router.classify_document("COMMERCIAL INVOICE\nInvoice No: INV-1\nTotal Amount USD 100")
    assert label == "commercial_invoice"
    assert src == "heuristic"
    assert conf > 0.5


def test_heuristic_lc_and_multi_detect():
    router = LLMRouter()
    router._groq_keys = []
    router.gemini_key = None
    text = (
        "MT700 ISSUE OF A DOCUMENTARY CREDIT\n"
        "COMMERCIAL INVOICE NO. INV-1\n"
        "PACKING LIST\n"
        "OCEAN BILL OF LADING\n"
        "CERTIFICATE OF ORIGIN\n"
        "MARINE CARGO INSURANCE CERTIFICATE\n"
        "ARAI TYPE APPROVAL CERTIFICATE\n"
    )
    found = router.detect_all_doc_types(text)
    assert "letter_of_credit" in found
    assert "commercial_invoice" in found
    assert "packing_list" in found
    assert "bill_of_lading" in found
    assert "certificate_of_origin" in found
    assert "insurance" in found
    assert "arai_type_approval" in found


def test_html_sections_from_seller_dossier():
    path = Path(r"C:\Users\Nachiket\Downloads\seller_presentation_pack_web_dossier.html")
    if not path.exists():
        return
    sections = _html_to_text_sections(path)
    assert len(sections) >= 5
    router = LLMRouter()
    router._groq_keys = []
    router.gemini_key = None
    found = router.detect_all_doc_types("\n\n".join(sections))
    for expected in (
        "letter_of_credit",
        "commercial_invoice",
        "packing_list",
        "bill_of_lading",
        "certificate_of_origin",
        "insurance",
    ):
        assert expected in found, f"missing {expected} in {found}"


def test_heuristic_extract_invoice_number():
    router = LLMRouter()
    router._groq_keys = []
    router.gemini_key = None
    fields, src = router.extract_fields("commercial_invoice", "Invoice No: INV-DEMO-1001\nDate: 01/01/2026")
    assert fields.get("invoice_number") == "INV-DEMO-1001"
    assert src == "heuristic"


def test_merge_keeps_first_header_and_appends_line_items():
    import json
    from types import SimpleNamespace

    from app.services.pipeline import append_extracted_field

    pack = SimpleNamespace(id="pack", fields=[])
    page1 = SimpleNamespace(id="page-1")
    page2 = SimpleNamespace(id="page-2")
    append_extracted_field(
        pack, page1, "seller", "MAHINDRA COMPONENT EXPORTS PVT. LTD.", 0.9, "model", False
    )
    append_extracted_field(pack, page2, "seller", "Aditya Sharma, VP — International Sales", 0.9, "model", False)
    append_extracted_field(
        pack,
        page1,
        "line_items",
        [{"part_no": "MCF-CS-VW-21-D", "description": "Forged Crankshaft"}],
        0.9,
        "model",
        False,
    )
    append_extracted_field(
        pack,
        page2,
        "line_items",
        [{"part_no": "MCE-BDR-256", "description": "Cast Iron Brake Disc Rotor"}],
        0.9,
        "model",
        False,
    )

    keys = [field.key for field in pack.fields]
    assert keys == ["seller", "line_items"]
    assert pack.fields[0].value == "MAHINDRA COMPONENT EXPORTS PVT. LTD."
    items = json.loads(pack.fields[1].value)
    assert [item["part_no"] for item in items] == ["MCF-CS-VW-21-D", "MCE-BDR-256"]
    assert items[0]["description"] == "Forged Crankshaft"


def test_result_hash_stable():
    a = sha256_text('[{"key":"a","value":"1"}]')
    b = sha256_text('[{"key":"a","value":"1"}]')
    assert a == b
