from app.schemas import InvoiceData, LineItem
from app.validator import normalize_date, validate


def make(**kw):
    base = dict(vendor="ACME", invoice_number="INV-1", date="2026-01-05", currency="USD",
                line_items=[LineItem(description="a", quantity=2, unit_price=10, amount=20),
                            LineItem(description="b", quantity=1, unit_price=5, amount=5)],
                subtotal=25, tax=2, total=27)
    base.update(kw)
    return InvoiceData(**base)


def codes(data):
    return {f.code for f in validate(data).flags}


def test_clean_invoice_passes():
    r = validate(make())
    assert not r.needs_review and not [f for f in r.flags if f.severity != "info"]


def test_total_mismatch_flagged():
    assert "TOTAL_MISMATCH" in codes(make(total=30))


def test_subtotal_mismatch_flagged():
    assert "SUBTOTAL_MISMATCH" in codes(make(subtotal=40, total=42))


def test_line_math_flagged():
    items = [LineItem(description="a", quantity=2, unit_price=10, amount=25)]
    assert "LINE_MATH" in codes(make(line_items=items, subtotal=25, tax=0, total=25))


def test_rounding_tolerance():
    assert "TOTAL_MISMATCH" not in codes(make(total=27.01))


def test_tax_included_is_info_not_error():
    r = validate(make(total=25))
    assert "TAX_INCLUDED" in {f.code for f in r.flags} and "TOTAL_MISMATCH" not in {f.code for f in r.flags}


def test_missing_fields_and_no_items():
    r = validate(InvoiceData())
    assert r.needs_review and {"MISSING_FIELD", "NO_LINE_ITEMS"} <= {f.code for f in r.flags}


def test_bad_date_flagged_and_dates_normalised():
    assert "BAD_DATE" in codes(make(date="31/02/2026"))
    assert normalize_date("05/08/2026") == "2026-08-05"   # day-first
    assert normalize_date("03/25/2026") == "2026-03-25"   # month-first fallback
    assert normalize_date("Nov 12, 2026") == "2026-11-12"


def test_string_numbers_are_coerced():
    d = InvoiceData(total="Rs. 1,234.50", tax="$12")
    assert d.total == 1234.5 and d.tax == 12.0
