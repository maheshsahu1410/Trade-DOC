from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Cache only when the engine itself is missing. A bad page must not disable OCR for later pages.
_paddle_missing = False
_tesseract_missing = False


class EngineMissing(RuntimeError):
    """Raised when an OCR engine cannot be loaded at all."""


def run_ocr(image_path: str) -> tuple[str, float, str]:
    """Run classic OCR. Prefer PaddleOCR; fall back to Tesseract; else stub.

    Returns (text, mean_confidence 0-1, engine_name).
    """
    global _paddle_missing, _tesseract_missing

    path = Path(image_path)
    if not path.exists():
        return "", 0.0, "missing_file"

    if not _paddle_missing:
        try:
            return _paddle_ocr(str(path))
        except EngineMissing as exc:
            _paddle_missing = True
            logger.warning("PaddleOCR unavailable (%s) — will skip for remaining pages", exc)
        except Exception as exc:  # noqa: BLE001
            logger.warning("PaddleOCR failed on %s (%s) — trying Tesseract", path.name, exc)

    if not _tesseract_missing:
        try:
            return _tesseract_ocr(str(path))
        except EngineMissing as exc:
            _tesseract_missing = True
            logger.warning("Tesseract unavailable (%s) — using stub/vision for remaining pages", exc)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Tesseract failed on %s (%s) — using stub/vision for this page", path.name, exc)

    return _stub_ocr(str(path))


def _tesseract_cmd() -> str | None:
    """Windows installs often are not on PATH until a new terminal is opened."""
    import shutil

    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in (
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ):
        if candidate.exists():
            return str(candidate)
    return None


def _paddle_ocr(image_path: str) -> tuple[str, float, str]:
    try:
        from paddleocr import PaddleOCR
    except ImportError as exc:
        raise EngineMissing(str(exc)) from exc

    # Use English + latin digits; disable angle cls for speed in MVP
    ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
    result = ocr.ocr(image_path, cls=True)
    lines: list[str] = []
    confs: list[float] = []
    if result:
        for block in result:
            if not block:
                continue
            for line in block:
                txt = line[1][0]
                conf = float(line[1][1])
                lines.append(txt)
                confs.append(conf)
    text = "\n".join(lines)
    mean_conf = sum(confs) / len(confs) if confs else 0.0
    return text, mean_conf, "paddleocr"


def _tesseract_ocr(image_path: str) -> tuple[str, float, str]:
    try:
        import pytesseract
    except ImportError as exc:
        raise EngineMissing(str(exc)) from exc
    from PIL import Image

    cmd = _tesseract_cmd()
    if not cmd:
        raise EngineMissing("tesseract executable not found")
    pytesseract.pytesseract.tesseract_cmd = cmd

    img = Image.open(image_path)
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    words = []
    confs = []
    for i, word in enumerate(data["text"]):
        w = (word or "").strip()
        if not w:
            continue
        words.append(w)
        try:
            c = float(data["conf"][i])
            if c >= 0:
                confs.append(c / 100.0)
        except (ValueError, TypeError):
            pass
    text = " ".join(words)
    mean_conf = sum(confs) / len(confs) if confs else 0.5
    return text, mean_conf, "tesseract"


def _stub_ocr(image_path: str) -> tuple[str, float, str]:
    """Offline stub so pipeline works without OCR binaries installed."""
    # Low confidence forces vision fallback when API keys are configured.
    name = Path(image_path).name
    return f"[stub OCR — install paddleocr or tesseract for local OCR]\n{name}", 0.1, "stub"
