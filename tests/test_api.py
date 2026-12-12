import os

os.environ["LLM_PROVIDER"] = "heuristic"  # no network in tests
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
SAMPLE = "Acme Ltd\nInvoice No: INV-9\nDate: 2026-02-01\nDescription Qty Price Amount\nWidget 2 10.00 20.00\nSubtotal 20.00\nTotal 20.00\n"


def test_extract_pasted_text():
    r = client.post("/api/extract", data={"text": SAMPLE})
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["total"] == 20.0 and body["needs_review"] is False


def test_extract_flags_wrong_total():
    r = client.post("/api/extract", data={"text": SAMPLE.replace("Total 20.00", "Total 25.00")})
    assert r.status_code == 200 and r.json()["needs_review"] is True
    assert any(f["code"] == "TOTAL_MISMATCH" for f in r.json()["flags"])


def test_empty_request_rejected():
    assert client.post("/api/extract").status_code == 400
    assert client.post("/api/extract", data={"text": "   "}).status_code == 400


def test_empty_file_rejected():
    assert client.post("/api/extract", files={"file": ("a.pdf", b"")}).status_code == 400


def test_wrong_file_type_rejected_by_magic_bytes():
    r = client.post("/api/extract", files={"file": ("evil.pdf", b"MZ\x90\x00 not a pdf")})
    assert r.status_code == 415


def test_oversized_upload_rejected():
    big = b"%PDF-" + b"0" * (6 * 1024 * 1024)
    assert client.post("/api/extract", files={"file": ("big.pdf", big)}).status_code == 413


def test_corrupt_pdf_is_handled_not_crashing():
    r = client.post("/api/extract", files={"file": ("x.pdf", b"%PDF-1.4 garbage")})
    assert r.status_code == 422


def test_text_too_long_rejected():
    assert client.post("/api/extract", data={"text": "a" * 25000}).status_code == 413


def test_revalidate_after_edit():
    payload = {"vendor": "A", "invoice_number": "1", "date": "2026-01-01", "total": 10, "subtotal": 8, "tax": 1}
    r = client.post("/api/validate", json=payload)
    assert r.status_code == 200 and any(f["code"] == "TOTAL_MISMATCH" for f in r.json()["flags"])


def test_csv_export_neutralises_formulas():
    r = client.post("/api/export-csv", json={"vendor": "=HYPERLINK(\"http://x\")", "invoice_number": "1", "total": 5,
                                               "line_items": [{"description": "+cmd", "amount": 5}]})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "'=HYPERLINK" in r.text and "'+cmd" in r.text
