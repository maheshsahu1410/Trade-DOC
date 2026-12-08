"""End-to-end and unit test suite verifying Gemini OCR accuracy and pipeline processing

on the actual Automobile_seller.pdf and Automobile_buyer.pdf trade documents.
"""

from pathlib import Path
import tempfile
import pytest
import pymupdf

from app.core.config import settings
from app.models.entities import PackStatus, TradePack
from app.services.llm_router import llm_router
from app.services.pipeline import _pdf_to_images, process_pack
from app.core.store import Store

SELLER_PDF = Path(r"C:\Users\mahes\Desktop\Automobile_seller.pdf")
BUYER_PDF = Path(r"C:\Users\mahes\Desktop\Automobile_buyer.pdf")


@pytest.fixture(autouse=True)
def check_pdf_availability():
    if not SELLER_PDF.exists():
        pytest.skip(f"Automobile_seller.pdf not found at {SELLER_PDF}")
    if not BUYER_PDF.exists():
        pytest.skip(f"Automobile_buyer.pdf not found at {BUYER_PDF}")


def test_pdf_page_counts_and_rasterization(tmp_path: Path):
    """Verify both PDFs load cleanly and rasterize into high-DPI image pages without error."""
    doc_s = pymupdf.open(SELLER_PDF)
    doc_b = pymupdf.open(BUYER_PDF)

    assert doc_s.page_count == 14, f"Expected 14 pages in seller pack, got {doc_s.page_count}"
    assert doc_b.page_count == 16, f"Expected 16 pages in buyer pack, got {doc_b.page_count}"
    doc_s.close()
    doc_b.close()

    # Rasterize 1 page to test image generation
    seller_images = _pdf_to_images(SELLER_PDF, tmp_path / "seller_raster")
    assert len(seller_images) == 14
    assert seller_images[0].exists()


def test_seller_pack_gemini_ocr_invoice_page():
    """Verify Gemini OCR accuracy on Page 4 (Commercial Invoice) of Automobile_seller.pdf."""
    if not llm_router.gemini_enabled:
        pytest.skip("Gemini API key not configured")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        doc = pymupdf.open(SELLER_PDF)
        page = doc[3]  # Page 4 (0-indexed: 3)
        pix = page.get_pixmap(dpi=150)
        img_path = tmp / "seller_invoice.png"
        pix.save(str(img_path))
        doc.close()

        # Run vision OCR
        text, conf, engine = llm_router.vision_ocr(str(img_path))

        assert conf >= 0.85, f"Expected high confidence >= 0.85, got {conf}"
        assert engine.startswith("gemini/"), f"Expected Gemini engine, got {engine}"
        assert len(text.strip()) > 200, "OCR text output was unexpectedly short"

        # Verify key document entities
        assert "MAHINDRA" in text.upper(), "Missing seller name in OCR text"
        assert "MM/EXP/2025/INV-0914" in text, "Missing invoice number in OCR text"
        assert "448,800" in text, "Missing total amount in OCR text"
        assert "VOLKSWAGEN" in text.upper(), "Missing buyer name in OCR text"

        # Verify classification
        label, c_conf, c_src = llm_router.classify_document(text)
        assert label == "commercial_invoice", f"Expected commercial_invoice, got {label}"

        # Verify field extraction
        fields, model = llm_router.extract_fields("commercial_invoice", text)
        assert fields.get("invoice_number") == "MM/EXP/2025/INV-0914"
        assert "448,800" in str(fields.get("amount", "")).replace(" ", "")
        assert "DB-EXP-2025-LC-99412" in str(fields.get("lc_number", ""))
        assert len(fields.get("line_items", [])) >= 1


def test_buyer_pack_gemini_ocr_invoice_page():
    """Verify Gemini OCR accuracy on Page 5 (Commercial Invoice) of Automobile_buyer.pdf."""
    if not llm_router.gemini_enabled:
        pytest.skip("Gemini API key not configured")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        doc = pymupdf.open(BUYER_PDF)
        page = doc[4]  # Page 5 (0-indexed: 4)
        pix = page.get_pixmap(dpi=150)
        img_path = tmp / "buyer_invoice.png"
        pix.save(str(img_path))
        doc.close()

        # Run vision OCR
        text, conf, engine = llm_router.vision_ocr(str(img_path))

        assert conf >= 0.85, f"Expected high confidence >= 0.85, got {conf}"
        assert engine.startswith("gemini/"), f"Expected Gemini engine, got {engine}"
        assert len(text.strip()) > 200, "OCR text output was unexpectedly short"

        # Verify key document entities
        assert "BHARAT PRECISION FORGINGS" in text.upper(), "Missing seller name in buyer OCR text"
        assert "BPF-EXP/2026/0892" in text, "Missing invoice number in buyer OCR text"
        assert "487,500" in text, "Missing total amount in buyer OCR text"
        assert "Bavaria Motorenwerke" in text or "BAVARIA" in text.upper(), "Missing buyer name in OCR text"

        # Verify classification
        label, c_conf, c_src = llm_router.classify_document(text)
        assert label == "commercial_invoice", f"Expected commercial_invoice, got {label}"

        # Verify field extraction
        fields, model = llm_router.extract_fields("commercial_invoice", text)
        assert fields.get("invoice_number") == "BPF-EXP/2026/0892"
        assert "487,500" in str(fields.get("amount", "")).replace(" ", "")
        assert "LC/2026/EUR/9982410" in str(fields.get("lc_number", ""))
        assert len(fields.get("line_items", [])) >= 2


def test_end_to_end_pipeline_on_seller_dossier_pages(tmp_path: Path):
    """Run an end-to-end pipeline test on a sliced sample PDF to verify process_pack()

    executes with zero errors, saves pages, extracts fields, and calculates SHA-256 result hash.
    """
    if not llm_router.gemini_enabled:
        pytest.skip("Gemini API key not configured")

    # Create a 2-page sample PDF (Commercial Invoice + Ocean Bill of Lading)
    sample_pdf = tmp_path / "sample_seller_trade_docs.pdf"
    src_doc = pymupdf.open(SELLER_PDF)
    new_doc = pymupdf.open()
    new_doc.insert_pdf(src_doc, from_page=3, to_page=3)  # Page 4: Invoice
    new_doc.insert_pdf(src_doc, from_page=7, to_page=7)  # Page 8: Bill of Lading
    new_doc.save(str(sample_pdf))
    new_doc.close()
    src_doc.close()

    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app):
        store = Store()
        pack = TradePack(
            filename=sample_pdf.name,
            organization_id="org_test",
            created_by_user_id="user_test",
            domain="automobile",
            declared_doc_type="auto",
            storage_path=str(sample_pdf),
        )
        store.save_pack(pack)

        # Process pack through pipeline
        processed = process_pack(store, pack.id)

        # Verify zero errors and valid status
        assert processed.status == PackStatus.needs_review, f"Expected needs_review, got {processed.status}"
        assert processed.error_message is None, f"Unexpected error: {processed.error_message}"
        assert len(processed.pages) == 2, f"Expected 2 pages, got {len(processed.pages)}"

        # Verify OCR engines and confidences
        for p in processed.pages:
            assert p.ocr_confidence is not None and p.ocr_confidence >= 0.85
            assert p.ocr_engine.startswith("gemini/")
            assert len((p.ocr_text or "").strip()) > 100

        # Verify fields were extracted
        assert len(processed.fields) > 0, "Expected extracted fields"
        assert processed.result_hash is not None and len(processed.result_hash) == 64
