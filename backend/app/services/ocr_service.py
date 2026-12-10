"""OCR fallback for scanned PDFs: render each page with PyMuPDF, read with Tesseract."""
from __future__ import annotations

import io
import logging
import os
import shutil
from dataclasses import dataclass

import pymupdf

logger = logging.getLogger(__name__)


@dataclass
class OcrResult:
    text: str
    mean_confidence: float  # 0-100, Tesseract word confidence
    page_count: int
    word_count: int


_WINDOWS_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
]


def find_tesseract() -> str | None:
    """TESSERACT_CMD, then PATH, then the standard Windows install folders."""
    from app.core.config import settings

    candidates = [settings.TESSERACT_CMD, shutil.which("tesseract"), *_WINDOWS_PATHS]
    return next((c for c in candidates if c and os.path.isfile(c)), None)


def is_available() -> bool:
    cmd = find_tesseract()
    if cmd is None:
        return False
    try:
        import pytesseract
    except ImportError:
        return False
    pytesseract.pytesseract.tesseract_cmd = cmd
    return True


def ocr_pdf(path: str, dpi: int = 300) -> OcrResult:
    if not is_available():
        raise RuntimeError("Tesseract OCR is not installed on this server")
    import pytesseract
    from PIL import Image

    texts: list[str] = []
    confidences: list[float] = []
    with pymupdf.open(path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=dpi)
            image = Image.open(io.BytesIO(pix.tobytes("png")))
            # Fix page rotation if Tesseract's orientation detection is confident.
            try:
                osd = pytesseract.image_to_osd(image, output_type=pytesseract.Output.DICT)
                if osd.get("rotate", 0):
                    image = image.rotate(-osd["rotate"], expand=True)
            except pytesseract.TesseractError:
                pass
            texts.append(pytesseract.image_to_string(image, config="--psm 6"))
            data = pytesseract.image_to_data(image, config="--psm 6", output_type=pytesseract.Output.DICT)
            confidences.extend(
                float(c) for c, w in zip(data["conf"], data["text"]) if w.strip() and float(c) >= 0
            )
        page_count = doc.page_count
    mean = sum(confidences) / len(confidences) if confidences else 0.0
    logger.info("OCR finished: %d words, mean confidence %.1f", len(confidences), mean)
    return OcrResult(text="\n".join(texts), mean_confidence=round(mean, 1), page_count=page_count, word_count=len(confidences))
