import os
import subprocess
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="invoiceiq-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["STAGE_DELAY_MS"] = "0"
os.environ["EXTRACTION_MODE"] = "heuristic"  # tests never call the live API
os.environ.pop("GEMINI_API_KEY", None)

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
INVOICES = BACKEND.parent / "sample_data" / "invoices"

import pytest  # noqa: E402


def _ensure_samples():
    if not (INVOICES / "01_happy_path_nimbus.pdf").exists():
        subprocess.run([sys.executable, str(INVOICES.parent / "generate_invoices.py")], check=True)


@pytest.fixture(scope="session", autouse=True)
def seeded():
    _ensure_samples()
    from seed import seed

    seed(reset=True)
    yield


@pytest.fixture()
def fresh(seeded):
    """Clear processed invoices (keeps vendors and POs) so each test is independent."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        client.post("/api/admin/reset-invoices")
        yield client


@pytest.fixture()
def db(fresh):
    from app.core.database import SessionLocal

    s = SessionLocal()
    yield s
    s.close()


def sample(name: str) -> Path:
    _ensure_samples()
    return next(INVOICES.glob(f"{name}*.pdf"))
