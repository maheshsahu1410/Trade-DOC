from unittest.mock import MagicMock, patch
from pathlib import Path
from PIL import Image

from app.core.config import settings
from app.services.llm_router import LLMRouter


def test_gemini_vision_ocr_unit(tmp_path: Path):
    # Create a temporary test image
    img_path = tmp_path / "test_doc.png"
    img = Image.new("RGB", (200, 100), color=(255, 255, 255))
    img.save(img_path)

    router = LLMRouter()
    router.gemini_key = "fake_key_for_test"

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = "COMMERCIAL INVOICE\nInvoice No: INV-100\nTotal: USD 5,000"
    mock_client.models.generate_content.return_value = mock_resp

    with patch.object(router, "_get_genai_client", return_value=mock_client):
        text, conf, engine = router._gemini_vision(str(img_path))

    assert "COMMERCIAL INVOICE" in text
    assert "INV-100" in text
    assert conf >= 0.85
    assert engine.startswith("gemini/")
    assert mock_client.models.generate_content.called


def test_gemini_model_fallback(tmp_path: Path):
    img_path = tmp_path / "test_doc_fallback.png"
    img = Image.new("RGB", (100, 100), color=(255, 255, 255))
    img.save(img_path)

    router = LLMRouter()
    router.gemini_key = "fake_key_for_test"

    mock_client = MagicMock()
    # First model call raises 503, second succeeds
    mock_resp = MagicMock()
    mock_resp.text = "BILL OF LADING\nBL No: MAEU123"
    mock_client.models.generate_content.side_effect = [
        RuntimeError("503 UNAVAILABLE: high demand"),
        mock_resp,
    ]

    with patch.object(router, "_get_genai_client", return_value=mock_client):
        text, conf, engine = router._gemini_vision(str(img_path))

    assert "BILL OF LADING" in text
    assert mock_client.models.generate_content.call_count == 2


def test_gemini_extract_structured():
    router = LLMRouter()
    router.gemini_key = "fake_key_for_test"

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = '{"invoice_number": "INV-2026-001", "amount": "125000", "currency": "USD"}'
    mock_client.models.generate_content.return_value = mock_resp

    with patch.object(router, "_get_genai_client", return_value=mock_client):
        data, model = router._gemini_extract("commercial_invoice", "sample raw text")

    assert data["invoice_number"] == "INV-2026-001"
    assert data["amount"] == "125000"
    assert data["currency"] == "USD"
    assert model.startswith("gemini/")


def test_gemini_classify_label():
    router = LLMRouter()
    router.gemini_key = "fake_key_for_test"

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.text = "Commercial Invoice"
    mock_client.models.generate_content.return_value = mock_resp

    with patch.object(router, "_get_genai_client", return_value=mock_client):
        label, conf, src = router._gemini_classify("COMMERCIAL INVOICE ...")

    assert label == "commercial_invoice"
    assert conf >= 0.85
    assert src.startswith("gemini/")


def test_vision_ocr_priority_order():
    router = LLMRouter()
    router.gemini_key = "gemini_key"
    router._groq_keys = ["groq_key"]

    with patch.object(router, "_gemini_vision", return_value=("Gemini OCR Text", 0.95, "gemini/test")):
        with patch.object(router, "_groq_vision", return_value=("Groq OCR Text", 0.75, "groq/test")):
            # When primary engine is gemini, gemini_vision is preferred
            text, conf, engine = router.vision_ocr("dummy.png")
            assert text == "Gemini OCR Text"
            assert conf == 0.95
            assert engine == "gemini/test"
