from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import event

from app.api import dashboard, invoices, purchase_orders, system
from app.core.config import settings
from app.core.database import engine, init_db
from app.core.logging import setup_logging

setup_logging()
logger = logging.getLogger("invoiceiq")

if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _):  # allow the live view to read while the pipeline writes
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()

app = FastAPI(title="InvoiceIQ API", version="1.0.0",
              description="AI-assisted invoice processing with deterministic validation and explainable decisions.")

origins = {settings.FRONTEND_ORIGIN, "http://localhost:3000", "http://127.0.0.1:3000"}
app.add_middleware(CORSMiddleware, allow_origins=sorted(origins), allow_origin_regex=r"https://.*\.(vercel\.app|onrender\.com)",
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error. See backend logs."})


@app.on_event("startup")
def _startup() -> None:
    init_db()
    logger.info("InvoiceIQ started. Extraction: %s. DB: %s",
                "Gemini " + settings.GEMINI_MODEL if settings.gemini_enabled else "rule-based TEST MODE",
                settings.DATABASE_URL.split("///")[0])


for r in (system.router, invoices.router, purchase_orders.router, dashboard.router):
    app.include_router(r)
