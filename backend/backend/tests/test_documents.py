"""Document mapping does not need a running MongoDB."""

from app.models.entities import DocType, DocumentPage, ExtractedField, PackStatus, TradePack


def test_pack_round_trip_keeps_pages_and_fields():
    page = DocumentPage(
        pack_id="pack-1",
        page_number=1,
        ocr_text="COMMERCIAL INVOICE",
        ocr_confidence=0.9,
        doc_type=DocType.commercial_invoice,
    )
    field = ExtractedField(pack_id="pack-1", page_id=page.id, key="invoice_number", value="INV-1", confidence=0.7)
    pack = TradePack(
        id="pack-1",
        filename="invoice.pdf",
        organization_id="org-1",
        sha256="abc",
        status=PackStatus.needs_review,
        pages=[page],
        fields=[field],
    )

    restored = TradePack.from_doc(pack.to_doc())

    assert restored.id == "pack-1"
    assert restored.status == PackStatus.needs_review
    assert restored.pages[0].doc_type == DocType.commercial_invoice
    assert restored.pages[0].ocr_text == "COMMERCIAL INVOICE"
    assert restored.fields[0].key == "invoice_number"
    assert restored.fields[0].page_id == page.id


def test_pipeline_hashing():
    from app.services.pipeline import sha256_text
    h = sha256_text("hello world")
    assert len(h) == 64
    assert h == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"


def test_pipeline_page_segments():
    from app.services.pipeline import _page_segments
    pages = [
        DocumentPage(pack_id="p1", page_number=1, doc_type=DocType.commercial_invoice),
        DocumentPage(pack_id="p1", page_number=2, doc_type=DocType.commercial_invoice),
        DocumentPage(pack_id="p1", page_number=3, doc_type=DocType.packing_list),
        DocumentPage(pack_id="p1", page_number=4, doc_type=DocType.commercial_invoice),
    ]
    segs = _page_segments(pages)
    assert len(segs) == 3
    assert segs[0][0] == "commercial_invoice" and len(segs[0][1]) == 2
    assert segs[1][0] == "packing_list" and len(segs[1][1]) == 1
    assert segs[2][0] == "commercial_invoice" and len(segs[2][1]) == 1


def test_pipeline_append_extracted_field():
    import json
    from app.services.pipeline import append_extracted_field

    pack = TradePack(id="p1", filename="test.pdf")
    page = DocumentPage(pack_id="p1", page_number=1)

    append_extracted_field(pack, page, "invoice_number", "INV-999", 0.9, "gemini", False)
    assert len(pack.fields) == 1
    assert pack.fields[0].value == "INV-999"

    # Duplicate scalar key ignored
    append_extracted_field(pack, page, "invoice_number", "INV-000", 0.9, "gemini", False)
    assert len(pack.fields) == 1
    assert pack.fields[0].value == "INV-999"

    # Line items appended
    append_extracted_field(pack, page, "line_items", [{"desc": "Item 1"}], 0.9, "gemini", False)
    assert len(pack.fields) == 2
    append_extracted_field(pack, page, "line_items", [{"desc": "Item 2"}], 0.9, "gemini", False)
    assert len(pack.fields) == 2
    parsed_items = json.loads(pack.fields[1].value)
    assert len(parsed_items) == 2
    assert parsed_items[0]["desc"] == "Item 1"
    assert parsed_items[1]["desc"] == "Item 2"

