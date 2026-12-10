"""Application configuration, read from environment variables."""
from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent

load_dotenv(PROJECT_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    return value if value not in (None, "") else default


class Settings:
    # Secrets / connections
    GEMINI_API_KEY: str | None = _env("GEMINI_API_KEY")
    GEMINI_MODEL: str = _env("GEMINI_MODEL", "gemini-2.5-flash")
    # Tried in order if the primary model is overloaded (503) or rate limited (429).
    GEMINI_FALLBACK_MODELS: str = _env("GEMINI_FALLBACK_MODELS", "gemini-3.5-flash-lite,gemini-3.8-flash,gemini-2.5-flash-lite")
    # Gemini 3+: thinking level low|medium|high ("low" is fastest).
    GEMINI_THINKING_LEVEL: str = _env("GEMINI_THINKING_LEVEL", "low")
    # Gemini 2.5: 0 = no "thinking" (fast). -1 = model default.
    GEMINI_THINKING_BUDGET: int = int(_env("GEMINI_THINKING_BUDGET", "0"))
    # "auto": send only extracted text for text-based PDFs, the file itself for scanned ones. "always": always send the file.
    GEMINI_SEND_PDF: str = _env("GEMINI_SEND_PDF", "auto")
    # Full path to tesseract if it is not on PATH (Windows default install is found automatically)
    TESSERACT_CMD: str | None = _env("TESSERACT_CMD")
    GEMINI_MAX_RETRIES: int = int(_env("GEMINI_MAX_RETRIES", "2"))
    GEMINI_RETRY_BACKOFF_S: float = float(_env("GEMINI_RETRY_BACKOFF_S", "2"))
    DATABASE_URL: str = _env("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'invoiceiq.db'}")
    FRONTEND_ORIGIN: str = _env("FRONTEND_ORIGIN", "http://localhost:3000")

    # Extraction mode: "auto" uses Gemini when a key is set, otherwise the
    # rule-based parser, which is always labelled as TEST MODE in the UI.
    EXTRACTION_MODE: str = _env("EXTRACTION_MODE", "auto")

    # Storage
    UPLOAD_DIR: Path = Path(_env("UPLOAD_DIR", str(BACKEND_DIR / "uploads")))
    MAX_UPLOAD_MB: int = int(_env("MAX_UPLOAD_MB", "10"))

    # Business rules (illustrative defaults, configurable)
    TOLERANCE_PERCENT: Decimal = Decimal(_env("TOLERANCE_PERCENT", "1"))
    TOLERANCE_ABSOLUTE: Decimal = Decimal(_env("TOLERANCE_ABSOLUTE", "500"))
    MIN_EXTRACTION_CONFIDENCE: float = float(_env("MIN_EXTRACTION_CONFIDENCE", "0.75"))
    MIN_OCR_CONFIDENCE: float = float(_env("MIN_OCR_CONFIDENCE", "60"))
    MIN_TEXT_CHARS: int = int(_env("MIN_TEXT_CHARS", "80"))
    POSSIBLE_DUPLICATE_WINDOW_DAYS: int = int(_env("POSSIBLE_DUPLICATE_WINDOW_DAYS", "10"))

    # Demo pacing: a short pause between stages so the live view is readable.
    # Measured stage durations exclude this pause. Set to 0 to disable.
    STAGE_DELAY_MS: int = int(_env("STAGE_DELAY_MS", "200"))

    DEMO_USER: str = _env("DEMO_USER", "ap.reviewer@demo.invoiceiq")

    @property
    def gemini_enabled(self) -> bool:
        if self.EXTRACTION_MODE == "heuristic":
            return False
        return bool(self.GEMINI_API_KEY)


settings = Settings()
settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
