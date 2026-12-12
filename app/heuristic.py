"""Offline regex extractor for *text* input.

Purpose: (1) lets the app and the test-suite run without an API key, and
(2) acts as a baseline to compare the LLM extractor against in eval.py.
It is deliberately simple; the LLM path is the primary extractor.
"""
from __future__ import annotations

import re
from typing import Optional

from .schemas import InvoiceData, LineItem
from .validator import normalize_date

NUM = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?!\w)")
TOTAL_RE = re.compile(r"^\s*(grand\s+total|total(?:\s+(?:due|amount|payable))?|amount\s+due|balance\s+due|net\s+payable)\b", re.I)
SUBTOTAL_RE = re.compile(r"^\s*sub[\s-]?total\b", re.I)
TAX_RE = re.compile(r"^\s*(gst|igst|vat|tax|sales\s+tax)\b", re.I)
DISC_RE = re.compile(r"^\s*(discount|promo|coupon)\b", re.I)
LABEL_RE = re.compile(r"^\s*(sub[\s-]?total|total|grand|amount\s+due|balance|net\s+payable|discount|promo|coupon|gst|igst|vat|tax|sales\s+tax)\b", re.I)
META_RE = re.compile(r"^\s*(invoice|inv\b|receipt|date|bill|tel|phone|gst(in)?\s*no|order|due|ship|address|cashier|from|to)\b", re.I)
HEADER_RE = re.compile(r"\b(item|description|service|qty|quantity|hours)\b.*\b(amount|price|total|rate|amt)\b", re.I)
INVNO_RE = re.compile(r"\b(?:invoice|inv|receipt|bill|order)\s*(?:no|number|num|#)?\.?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]*\d[A-Z0-9\-/]*)", re.I)
DATE_CANDIDATES = re.compile(
    r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}|[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4}")


def _num(tok: str) -> float:
    return float(tok.replace(",", ""))


def _last_number(line: str) -> Optional[float]:
    toks = NUM.findall(line)
    return _num(toks[-1]) if toks else None


def _find_currency(text: str) -> Optional[str]:
    m = re.search(r"\b(USD|INR|EUR|GBP)\b", text)
    if m:
        return m.group(1)
    for pat, code in ((r"₹|\bRs\.?", "INR"), (r"\$", "USD"), (r"€", "EUR"), (r"£", "GBP")):
        if re.search(pat, text):
            return code
    return None


def _find_date(lines: list[str]) -> Optional[str]:
    ordered = [l for l in lines if re.search(r"date", l, re.I) and not re.search(r"due", l, re.I)] + lines
    for line in ordered:
        for cand in DATE_CANDIDATES.findall(line):
            iso = normalize_date(cand)
            if iso:
                return iso
    return None


def _parse_item(line: str) -> Optional[LineItem]:
    toks = list(NUM.finditer(line))
    if not toks:
        return None
    last = toks[-3:]
    vals = [_num(m.group()) for m in last]
    desc = line
    for m in reversed(last):
        desc = desc[:m.start()] + " " + desc[m.end():]
    desc = re.sub(r"(?i)\b(rs\.?|usd|inr|eur|hrs?|x)\b|[@×$€₹£]", " ", desc)
    desc = re.sub(r"\s+", " ", desc).strip(" -:.,")
    if len(vals) >= 3:
        return LineItem(description=desc, quantity=vals[0], unit_price=vals[1], amount=vals[2])
    if len(vals) == 2:
        return LineItem(description=desc, quantity=vals[0], amount=vals[1])
    return LineItem(description=desc, amount=vals[0])


def extract_from_text(text: str) -> InvoiceData:
    lines = [re.sub(r"\s+", " ", l.replace("|", " ")).strip() for l in text.splitlines()]
    lines = [l for l in lines if l]
    if not lines:
        return InvoiceData(confidence="low")

    # vendor: first line that is not a document title
    vendor = None
    for i, l in enumerate(lines):
        if re.match(r"^(tax\s+)?(invoice|receipt)\b\s*$", l, re.I):
            continue
        vendor = re.sub(r"^(from)\s*:\s*", "", l, flags=re.I)
        break

    invoice_number = None
    for l in lines:
        m = INVNO_RE.search(l)
        if m:
            invoice_number = m.group(1)
            break

    # locate the item region
    first_total = next((i for i, l in enumerate(lines) if LABEL_RE.match(l) and NUM.search(l)), len(lines))
    header_idx = next((i for i, l in enumerate(lines) if HEADER_RE.search(l) and i < first_total), None)
    if header_idx is not None:
        start = header_idx + 1
    else:
        meta = [i for i, l in enumerate(lines) if META_RE.match(l) and i < first_total]
        start = (max(meta) + 1) if meta else 1

    items = []
    for l in lines[start:first_total]:
        if META_RE.match(l):
            continue
        item = _parse_item(l)
        if item:
            items.append(item)

    subtotal = tax = discount = total = None
    for l in lines:
        n = _last_number(l)
        if n is None:
            continue
        if SUBTOTAL_RE.match(l):
            subtotal = n
        elif TOTAL_RE.match(l):
            total = n
        elif DISC_RE.match(l):
            discount = abs(n)
        elif TAX_RE.match(l):
            tax = n

    date = _find_date(lines)
    found = sum(x is not None for x in (vendor, invoice_number, date, total)) + (1 if items else 0)
    confidence = "high" if found == 5 else "medium" if found == 4 else "low"

    return InvoiceData(
        vendor=vendor, invoice_number=invoice_number, date=date,
        currency=_find_currency(text), line_items=items, subtotal=subtotal,
        discount=discount, tax=tax, total=total, confidence=confidence,
        notes="Extracted by offline heuristic baseline.",
    )
