"""FastAPI app: upload/paste -> extract -> validate -> edit -> CSV export."""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path
import logging
logging.basicConfig(level=logging.INFO)

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

load_dotenv()

from .extractor import ExtractionError, detect_kind, extract  # noqa: E402
from .schemas import ExtractionResult, InvoiceData, ReviewResult  # noqa: E402
from .validator import validate  # noqa: E402

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_MB", "5")) * 1024 * 1024
MAX_TEXT_CHARS = 20_000
STATIC = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="Invoice & Receipt Data Extractor", version="1.0.0")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health():
    from .extractor import pick_provider
    return {"status": "ok", "provider": pick_provider()}


@app.post("/api/extract", response_model=ExtractionResult)
async def extract_endpoint(file: UploadFile | None = File(None), text: str | None = Form(None)):
    """Accepts EITHER an uploaded PDF/image OR pasted text."""
    if file is not None and file.filename:
        blob = await file.read(MAX_UPLOAD_BYTES + 1)  # bounded read: never load an unbounded body
        if not blob:
            raise HTTPException(400, "The uploaded file is empty.")
        if len(blob) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
        kind = detect_kind(blob)
        if kind is None:
            raise HTTPException(415, "Unsupported file type. Upload a PDF, PNG, JPG or WebP.")
        args = dict(kind=kind, data=blob)
    elif text and text.strip():
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(413, f"Pasted text is longer than {MAX_TEXT_CHARS} characters.")
        args = dict(kind="text", text=text)
    else:
        raise HTTPException(400, "Provide a file or paste some text.")

    try:
        data, provider = await run_in_threadpool(lambda: extract(**args))
    except ExtractionError as e:
        raise HTTPException(422, str(e))

    review = validate(data)
    return ExtractionResult(**review.model_dump(), source_type=args["kind"], provider=provider)


@app.post("/api/validate", response_model=ReviewResult)
def validate_endpoint(data: InvoiceData):
    """Re-run the rule checks after the user edits fields in the UI."""
    return validate(data)


def _safe_cell(value):
    """Neutralise CSV/Excel formula injection in text cells (=, +, -, @ prefixes)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


CSV_COLUMNS = ["invoice_number", "vendor", "date", "currency", "line_no", "description", "quantity",
               "unit_price", "amount", "subtotal", "discount", "tax", "total", "review_status", "flags"]


@app.post("/api/export-csv")
def export_csv(data: InvoiceData):
    review = validate(data)
    d = review.data
    status = "needs_review" if review.needs_review else "ok"
    flags = ";".join(f.code for f in review.flags if f.severity != "info")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    header = [d.invoice_number, d.vendor, d.date, d.currency]
    footer = [d.subtotal, d.discount, d.tax, d.total, status, flags]
    rows = d.line_items or [None]
    for i, li in enumerate(rows, start=1):
        line = ([i, li.description, li.quantity, li.unit_price, li.amount] if li else ["", "", "", "", ""])
        writer.writerow([_safe_cell(c) for c in header + line + footer])
    return Response(
        buf.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="invoice.csv"'},
    )
