"""Deterministic, rule-based validation.

LLMs are unreliable at arithmetic, so all numeric/date checks live here in plain
Python and run on every extraction *and* every time the user edits a field.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from .schemas import InvoiceData, ReviewResult, ValidationFlag

TOLERANCE = 0.02  # absolute tolerance for rounding differences

_DATE_FORMATS = (
    "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d %b %Y", "%d %B %Y",
    "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%Y/%m/%d", "%d/%m/%y", "%d-%b-%Y",
)
_MONTH_FIRST = ("%m/%d/%Y", "%m-%d-%Y")


def normalize_date(raw: Optional[str]) -> Optional[str]:
    """Return YYYY-MM-DD, or None if the string is not a real date.

    Numeric dates are read day-first (DD/MM/YYYY, the Indian convention); we only
    fall back to month-first when day-first is impossible (e.g. 03/25/2026).
    """
    if not raw:
        return None
    raw = raw.strip()
    for fmt in _DATE_FORMATS + _MONTH_FIRST:
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE


def validate(data: InvoiceData) -> ReviewResult:
    """Normalise what we safely can and attach flags for everything suspicious."""
    data = data.model_copy(deep=True)
    flags: list[ValidationFlag] = []

    def add(code, severity, field, message):
        flags.append(ValidationFlag(code=code, severity=severity, field=field, message=message))

    # 1. Missing required fields -------------------------------------------------
    for field, label in (("vendor", "Vendor"), ("invoice_number", "Invoice number"),
                         ("date", "Date"), ("total", "Total")):
        if getattr(data, field) in (None, ""):
            add("MISSING_FIELD", "warning", field, f"{label} is missing.")
    if not data.line_items:
        add("NO_LINE_ITEMS", "warning", "line_items", "No line items were found.")
    if not data.currency:
        add("NO_CURRENCY", "info", "currency", "Currency could not be determined.")

    # 2. Date format -------------------------------------------------------------
    if data.date:
        iso = normalize_date(data.date)
        if iso is None:
            add("BAD_DATE", "warning", "date", f"'{data.date}' is not a valid date; use YYYY-MM-DD.")
        else:
            data.date = iso

    # 3. Per-line arithmetic: quantity x unit price = amount ----------------------
    for i, li in enumerate(data.line_items):
        if None not in (li.quantity, li.unit_price, li.amount):
            expected = round(li.quantity * li.unit_price, 2)
            if not _close(expected, li.amount):
                add("LINE_MATH", "error", f"line_items.{i}.amount",
                    f"Line {i + 1}: {li.quantity:g} x {li.unit_price:,.2f} = {expected:,.2f}, "
                    f"but the amount is {li.amount:,.2f}.")
        if any(v is not None and v < 0 for v in (li.quantity, li.unit_price)):
            add("NEGATIVE_VALUE", "warning", f"line_items.{i}", f"Line {i + 1} has a negative quantity or price.")

    # 4. Line items vs subtotal ----------------------------------------------------
    amounts = [li.amount for li in data.line_items if li.amount is not None]
    items_sum = round(sum(amounts), 2) if amounts else None
    if items_sum is not None and data.subtotal is not None and not _close(items_sum, data.subtotal):
        add("SUBTOTAL_MISMATCH", "error", "subtotal",
            f"Line items add up to {items_sum:,.2f}, but the subtotal is {data.subtotal:,.2f}.")

    # 5. Subtotal - discount + tax = total -----------------------------------------
    base = data.subtotal if data.subtotal is not None else items_sum
    if data.total is not None and data.total < 0:
        add("NEGATIVE_VALUE", "warning", "total", "Total is negative.")
    if base is not None and data.total is not None:
        pre_tax = base - (data.discount or 0.0)
        expected = round(pre_tax + (data.tax or 0.0), 2)
        if not _close(expected, data.total):
            if data.tax and _close(pre_tax, data.total):
                add("TAX_INCLUDED", "info", "tax",
                    "Total equals the pre-tax amount, so tax looks already included in the prices.")
            else:
                add("TOTAL_MISMATCH", "error", "total",
                    f"Subtotal {base:,.2f} - discount {data.discount or 0:,.2f} + tax {data.tax or 0:,.2f} "
                    f"= {expected:,.2f}, but the total is {data.total:,.2f}.")

    # 6. Model's own confidence ---------------------------------------------------
    if data.confidence == "low":
        add("LOW_CONFIDENCE", "warning", None, "The extractor reported low confidence; check every field.")

    needs_review = any(f.severity in ("error", "warning") for f in flags)
    return ReviewResult(data=data, flags=flags, needs_review=needs_review)
