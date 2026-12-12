# Invoice & Receipt Data Extractor

Upload an invoice (PDF / PNG / JPG / WebP) or paste its text. The app extracts structured fields into a
**Pydantic-validated JSON schema**, runs **rule-based checks** (line items vs. totals, dates, missing fields),
flags mismatches for **human review**, lets you **edit** the fields, and **exports CSV**.
# Invoice & Receipt Data Extractor

**Live demo:** https://invoice-extractor-w2d9.onrender.com/
**Source code:** https://github.com/yuvika-AG/invoice-extractor

> The demo runs on a free tier, so the first load after a quiet period can take 30–60 seconds while it wakes up.
## Quick start
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                   # add ONE API key (Gemini or Anthropic)
uvicorn app.main:app --reload                          # open http://127.0.0.1:8000
```
No key? Set `LLM_PROVIDER=heuristic` to try pasted text / text-based PDFs with the offline regex baseline.
Images and scanned PDFs need an LLM key. Interactive API docs: `/docs`.

```bash
python scripts/generate_samples.py   # (re)create the 15 sample documents + ground truth
python eval.py                       # field-level accuracy with your configured LLM
python eval.py --ext pdf             # same, on the PDF copies
pytest -q                            # 19 tests: validator rules + API edge cases
```

## How it works
```
text / PDF / image -> extractor.py -> InvoiceData (Pydantic) -> validator.py -> flags + needs_review
                      (LLM, JSON-only prompt,    strict schema      (plain Python rules)
                       one retry on bad JSON)
UI: original (left) | editable fields + flags (right) -> /api/validate on edit -> /api/export-csv
```
| File | Role |
|---|---|
| `app/schemas.py` | `InvoiceData`, `LineItem`, flags. Coerces "Rs. 1,234.50" to numbers; rejects unknown keys. |
| `app/extractor.py` | PDF text via pypdf (images via pypdfium2 if scanned), prompt, Gemini/Anthropic call, JSON parse + retry. |
| `app/validator.py` | Deterministic checks. Re-run on every edit. |
| `app/heuristic.py` | Offline regex extractor: runs without a key, and is the baseline in `eval.py`. |
| `app/main.py` | `/api/extract`, `/api/validate`, `/api/export-csv`, upload hardening. |
| `static/index.html` | Single-page UI (no build step). |

### Validation rules (`validator.py`, tolerance ±0.02)
| Code | Severity | Meaning |
|---|---|---|
| `LINE_MATH` | error | quantity × unit price ≠ line amount |
| `SUBTOTAL_MISMATCH` | error | sum of line amounts ≠ subtotal |
| `TOTAL_MISMATCH` | error | subtotal − discount + tax ≠ total |
| `MISSING_FIELD`, `NO_LINE_ITEMS`, `BAD_DATE`, `LOW_CONFIDENCE`, `NEGATIVE_VALUE` | warning | needs a human look |
| `TAX_INCLUDED`, `NO_CURRENCY` | info | informational; does not block |

`needs_review` is true if any error or warning exists. Exported CSV carries `review_status` and the flag codes.

## Sample dataset and accuracy
`samples/` holds 15 documents (each as `.txt` and `.pdf`) with ground truth in `samples/ground_truth/`:
4 layouts (classic invoice, thermal receipt incl. one headerless, markdown/SaaS table, hourly service invoice),
3 currencies (INR with lakh grouping, USD, EUR), 4 date styles, with/without tax, discount, and subtotal,
and **4 deliberately wrong documents** (wrong total, wrong line amount, wrong subtotal, wrong tax).
Ground truth is what is *printed*, so extraction accuracy and error detection are measured separately.

**Offline heuristic baseline (measured, `python eval.py --provider heuristic`):** 100% on all 8 fields,
all 4 layouts; validator caught 4/4 erroneous documents with 0/11 false alarms (see `eval_results.md`).
Caveat: the samples are synthetic and written by the same author as the regex rules, so this number mainly proves the
pipeline and validator work end to end. It says little about real-world invoices.

**LLM result (fill in after running `python eval.py` with your key):**

| Field | Accuracy |
|---|---|
| vendor / invoice_number / date / currency | _run eval_ |
| subtotal / tax / total / line_items | _run eval_ |
| Erroneous docs caught | _run eval_ |

Then add 3-5 *real* (anonymised) invoices to `samples/` with ground-truth JSON for a more honest figure.

## Security and safety
- **Secrets:** keys come from environment variables (`python-dotenv`); `.env` is git-ignored, `.env.example` is committed with blanks. API keys are sent in headers, never in URLs, and never logged or returned to the client.
- **Upload hardening:** 5 MB cap enforced with a bounded read; file type decided by **magic bytes**, not filename or Content-Type; only PDF/PNG/JPEG/WebP; PDFs limited to 10 pages (3 rendered as images); pasted text capped at 20,000 characters; corrupt/encrypted PDFs return a clean 422.
- **Prompt injection:** the prompt marks document content as untrusted data; model output must pass Pydantic; and the validator is independent of the model, so a manipulated total still gets flagged.
- **CSV injection:** text cells beginning with `= + - @` are prefixed with `'` so spreadsheets don't execute them.
- **XSS:** the UI writes extracted text with `textContent`/`value`, never `innerHTML`.
- **Errors:** upstream API failures are mapped to generic messages (no stack traces or keys).
- **Before pushing:** run `git status` and `git log -p | grep -i -E "api_key|secret"` to confirm nothing sensitive is committed.

## Engineering decisions
- **FastAPI + Pydantic:** native schema validation, async uploads, automatic OpenAPI docs. The same `InvoiceData` model is the LLM output contract, the API contract, and the CSV source.
- **Arithmetic in code, not in the prompt:** LLMs mis-add. The prompt tells the model to copy numbers *as printed*; Python decides whether they are consistent.
- **Numeric dates are day-first** (DD/MM/YYYY) with month-first fallback. This is a documented assumption for Indian invoices.
- **Heuristic fallback:** keeps tests deterministic, works offline, and gives a baseline to measure the LLM against.
- **Direct HTTP calls (httpx)** instead of vendor SDKs: fewer dependencies and the provider code is ~20 lines each.

## Known limitations and next steps
- European number formats (`1.234,50`) are not handled by the heuristic baseline (the LLM usually copes).
- Multi-page invoices: only the first 3 pages are sent as images; line items spanning pages could be missed. Next: per-page extraction and merge.
- Tax-inclusive receipts are reported as `TAX_INCLUDED` info rather than an error; per-rate tax breakdowns (CGST/SGST) are not modelled.
- No auth or rate limiting; deploy behind a reverse proxy before exposing publicly.
- Next: bounding-box highlighting of where each field was read, and a confidence score per field.
### Image test (inv_16.png, template invoice)
Gemini extracted 8/8 fields correctly from a rendered invoice image, including
the month-first date 12/9/2019 (despite the prompt's day-first default, the model
used the due date to infer the order). Limits: one clean, digital image only.
Not yet tested: phone photos, skewed or blurry scans, ambiguous dates with no hint.
