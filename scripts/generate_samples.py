"""Generate 15 varied sample invoices/receipts (.txt + .pdf) with ground-truth JSON.

4 layouts (classic, receipt, table, service), 3 currencies, 4 date styles, and
4 deliberately erroneous documents. Ground truth = what is PRINTED on the
document (even when the printed math is wrong), so field accuracy and error
detection are measured separately.

Run:  python scripts/generate_samples.py
"""
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT, GT = ROOT / "samples", ROOT / "samples" / "ground_truth"
OUT.mkdir(exist_ok=True)
GT.mkdir(exist_ok=True)

DATE_FMT = {"iso": "%Y-%m-%d", "dmy": "%d/%m/%Y", "long": "%d %b %Y", "us": "%b %d, %Y"}
PREFIX = {"USD": "$", "INR": "Rs. ", "EUR": "EUR "}


def plain(x):
    return f"{x:,.2f}"


def indian(x):
    whole, frac = f"{x:.2f}".split(".")
    if len(whole) > 3:
        head, tail, parts = whole[:-3], whole[-3:], []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"{whole}.{frac}"


def build(n, layout, vendor, address, number, d, datefmt, cur, items, tax_rate=0.0, tax_label="GST",
          discount=0.0, err=None, fmt=plain, headerless=False):
    rows = [dict(description=desc, quantity=q, unit_price=u, amount=round(q * u, 2)) for desc, q, u in items]
    subtotal = round(sum(r["amount"] for r in rows), 2)
    tax = round((subtotal - discount) * tax_rate, 2) if tax_rate else None
    total = round(subtotal - discount + (tax or 0), 2)
    doc = dict(rows=rows, subtotal=subtotal, discount=discount or None, tax=tax, total=total)
    if err:  # inject an error into PRINTED values only
        kind, *args = err
        if kind == "total":
            doc["total"] = round(total + args[0], 2)
        elif kind == "subtotal":
            doc["subtotal"] = round(subtotal + args[0], 2)
            doc["total"] = round(doc["subtotal"] - discount + (tax or 0), 2)
        elif kind == "item_amount":
            rows[args[0]]["amount"] = round(rows[args[0]]["amount"] + args[1], 2)
        elif kind == "tax":
            doc["tax"] = round(tax + args[0], 2)
    p = PREFIX[cur]
    when = d.strftime(DATE_FMT[datefmt])
    show_sub = layout != "receipt" or bool(tax_rate or discount)
    text = render(layout, vendor, address, number, when, p, doc, tax_rate, tax_label, fmt, show_sub, headerless, cur)
    gt = dict(file=f"inv_{n:02d}", layout=layout, vendor=vendor, invoice_number=number, date=d.isoformat(),
              currency=cur, subtotal=doc["subtotal"] if show_sub else None, tax=doc["tax"], total=doc["total"],
              line_items=rows, expect_flag=bool(err))
    return text, gt


def render(layout, vendor, address, number, when, p, doc, rate, tax_label, fmt, show_sub, headerless, cur):
    L, rows = [], doc["rows"]
    pct = f"{rate * 100:g}%"
    if layout == "classic":
        L += [vendor, address, "", "INVOICE", f"Invoice No: {number}", f"Date: {when}", "Bill To: Globex Corporation", "",
              f"{'Description':<26}{'Qty':>5}{'Unit Price':>14}{'Amount':>14}", "-" * 59]
        for r in rows:
            L.append(f"{r['description']:<26}{r['quantity']:>5g}{p + fmt(r['unit_price']):>14}{p + fmt(r['amount']):>14}")
        L.append("-" * 59)
        L.append(f"{'Subtotal':>45}{p + fmt(doc['subtotal']):>14}")
        if doc["discount"]:
            L.append(f"{'Discount':>45}{'-' + p + fmt(doc['discount']):>14}")
        if doc["tax"] is not None:
            L.append(f"{tax_label + ' (' + pct + ')':>45}{p + fmt(doc['tax']):>14}")
        L.append(f"{'TOTAL':>45}{p + fmt(doc['total']):>14}")
        L += ["", "Payment due within 30 days. Thank you for your business."]
    elif layout == "receipt":
        L += [vendor.upper(), address]
        if not headerless:
            L += [f"Receipt No: {number}", f"Date: {when}", "-" * 34, f"{'ITEM':<16}{'QTY':>4}{'PRICE':>7}{'AMT':>7}"]
        else:
            L += [f"Receipt #{number}", f"Date: {when}", "-" * 34]
        for r in rows:
            if headerless:
                L.append(f"{r['quantity']:g} x {r['description']} @ {fmt(r['unit_price'])}  {fmt(r['amount'])}")
            else:
                L.append(f"{r['description']:<16}{r['quantity']:>4g}{fmt(r['unit_price']):>7}{fmt(r['amount']):>7}")
        L.append("-" * 34)
        if show_sub:
            L.append(f"SUBTOTAL {p}{fmt(doc['subtotal'])}")
        if doc["discount"]:
            L.append(f"DISCOUNT -{p}{fmt(doc['discount'])}")
        if doc["tax"] is not None:
            L.append(f"{tax_label} ({pct}) {p}{fmt(doc['tax'])}")
        L += [f"TOTAL {p}{fmt(doc['total'])}", "", "*** THANK YOU, VISIT AGAIN ***"]
    elif layout == "table":
        L += [vendor, f"Subscription Invoice - {address}", f"Invoice Number: {number}", f"Issued: {when}", "",
              "| Item | Qty | Rate | Amount |", "|---|---|---|---|"]
        for r in rows:
            L.append(f"| {r['description']} | {r['quantity']:g} | {p}{fmt(r['unit_price'])} | {p}{fmt(r['amount'])} |")
        L.append(f"| | | Subtotal | {p}{fmt(doc['subtotal'])} |")
        if doc["discount"]:
            L.append(f"| | | Discount | -{p}{fmt(doc['discount'])} |")
        if doc["tax"] is not None:
            L.append(f"| | | {tax_label} {pct} | {p}{fmt(doc['tax'])} |")
        L.append(f"| | | Total Due | {p}{fmt(doc['total'])} |")
    else:  # service
        L += ["INVOICE", vendor, address, "", f"Invoice Date: {when}", f"Invoice No.: {number}", "Due Date: 30 days from invoice date",
              "", f"{'Service':<30}{'Hours':>6}{'Rate':>15}{'Total':>15}"]
        for r in rows:
            L.append(f"{r['description']:<30}{r['quantity']:>6g}{p + fmt(r['unit_price']):>15}{p + fmt(r['amount']):>15}")
        L.append(f"{'Subtotal':>51}{p + fmt(doc['subtotal']):>15}")
        if doc["tax"] is not None:
            L.append(f"{tax_label + ' @ ' + pct:>51}{p + fmt(doc['tax']):>15}")
        L.append(f"{'Amount Due':>51}{p + fmt(doc['total']):>15}")
    return "\n".join(L) + "\n"


D = date
SAMPLES = [
    # --- clean documents -----------------------------------------------------------
    dict(layout="classic", vendor="Northwind Traders", address="14 Harbor Road, Seattle", number="INV-2041", d=D(2026, 3, 14), datefmt="iso", cur="USD",
         items=[("Office chairs", 4, 129.50), ("Standing desk", 2, 349.00)], tax_rate=0.08, tax_label="Tax"),
    dict(layout="classic", vendor="Sharma Stationers Pvt Ltd", address="45 MG Road, Bengaluru", number="SS/26/0198", d=D(2026, 4, 2), datefmt="long", cur="INR",
         items=[("A4 paper reams", 20, 285.00), ("Ball pens (box)", 15, 120.00), ("Stapler heavy duty", 3, 450.00)], tax_rate=0.18),
    dict(layout="classic", vendor="Brightline Print Studio", address="9 Elm Street, Austin", number="BL-7730", d=D(2026, 5, 21), datefmt="us", cur="USD",
         items=[("Brochure printing", 500, 0.85), ("Poster design", 1, 240.00)], discount=50.00),
    dict(layout="receipt", vendor="Blue Tokai Cafe", address="Indiranagar, Bengaluru", number="R-88412", d=D(2026, 6, 8), datefmt="dmy", cur="INR",
         items=[("Cappuccino", 2, 220.00), ("Veg Sandwich", 1, 260.00), ("Brownie", 2, 180.00), ("Cold Brew", 1, 240.00)], tax_rate=0.05),
    dict(layout="receipt", vendor="Daily Mart", address="Koramangala, Bengaluru", number="55120", d=D(2026, 6, 9), datefmt="dmy", cur="INR",
         items=[("Milk 1L", 3, 56.00), ("Brown Bread", 2, 48.00), ("Eggs tray", 1, 120.00)], headerless=True, tax_rate=0.0),
    dict(layout="table", vendor="CloudNest Inc", address="SaaS Billing", number="CN-2026-0412", d=D(2026, 7, 1), datefmt="iso", cur="USD",
         items=[("Pro plan seats", 5, 20.00), ("Extra storage 100GB", 2, 15.00), ("Priority support", 1, 99.00)]),
    dict(layout="table", vendor="Lumen Analytics GmbH", address="Data Platform", number="LA-55901", d=D(2026, 7, 15), datefmt="long", cur="EUR",
         items=[("Dashboard licence", 3, 89.00), ("API calls pack", 4, 45.50), ("Onboarding session", 1, 300.00), ("Training seat", 2, 120.00)], tax_rate=0.20, tax_label="VAT"),
    dict(layout="service", vendor="Kiran & Co Consulting", address="22 Residency Road, Bengaluru", number="KC-1187", d=D(2026, 8, 5), datefmt="dmy", cur="INR",
         items=[("API design consulting", 12, 1500.00), ("Code review", 8, 1200.00), ("Architecture workshop", 6, 5000.00)], tax_rate=0.18, fmt=indian),
    dict(layout="service", vendor="Pixel Forge Studio", address="3 Market Lane, Portland", number="PF-0092", d=D(2026, 8, 19), datefmt="us", cur="USD",
         items=[("UI design", 20, 75.00), ("Prototype testing", 5, 60.00)]),
    dict(layout="classic", vendor="Verma Hardware", address="Shop 7, Chickpet, Bengaluru", number="VH-3321", d=D(2026, 9, 3), datefmt="dmy", cur="INR",
         items=[("Industrial drill machine", 1, 24500.00)], tax_rate=0.18, fmt=indian),
    dict(layout="table", vendor="Orbit Logistics Pvt Ltd", address="Freight Services", number="OL-9087", d=D(2026, 9, 25), datefmt="iso", cur="INR",
         items=[("Pallet transport", 6, 3200.00), ("Warehouse handling", 6, 850.00), ("Insurance cover", 1, 1500.00), ("Fuel surcharge", 1, 2100.00),
                ("Loading crew", 2, 900.00), ("Documentation", 1, 450.00)], tax_rate=0.12, fmt=indian),
    # --- deliberately erroneous documents ------------------------------------------
    dict(layout="classic", vendor="Summit Office Supply", address="88 Pine Avenue, Denver", number="SO-4410", d=D(2026, 10, 7), datefmt="iso", cur="USD",
         items=[("Whiteboards", 3, 89.00), ("Markers (pack)", 10, 12.50)], tax_rate=0.07, tax_label="Tax", err=("total", 20.00)),
    dict(layout="table", vendor="Nimbus Hosting", address="Cloud Invoice", number="NH-3098", d=D(2026, 10, 18), datefmt="long", cur="USD",
         items=[("VPS instance", 3, 40.00), ("Backup add-on", 3, 8.00), ("Domain renewal", 1, 15.00)], err=("item_amount", 1, 6.00)),
    dict(layout="receipt", vendor="Fresh Basket Grocers", address="HSR Layout, Bengaluru", number="FB-7712", d=D(2026, 11, 2), datefmt="dmy", cur="INR",
         items=[("Rice 5kg", 2, 430.00), ("Toor dal 1kg", 2, 165.00), ("Cooking oil 1L", 1, 180.00)], tax_rate=0.05, err=("subtotal", -50.00)),
    dict(layout="service", vendor="Anand Legal Associates", address="12 Brigade Road, Bengaluru", number="AL-0561", d=D(2026, 11, 20), datefmt="dmy", cur="INR",
         items=[("Contract drafting", 5, 4000.00), ("Client meeting", 3, 2500.00)], tax_rate=0.18, fmt=indian, err=("tax", 450.00)),
]

if __name__ == "__main__":
    for n, spec in enumerate(SAMPLES, start=1):
        text, gt = build(n, **spec)
        (OUT / f"inv_{n:02d}.txt").write_text(text, encoding="utf-8")
        (GT / f"inv_{n:02d}.json").write_text(json.dumps(gt, indent=2), encoding="utf-8")
        try:  # optional PDF copy (monospace so columns survive text extraction)
            from reportlab.lib.pagesizes import A4
            from reportlab.pdfgen import canvas
            c = canvas.Canvas(str(OUT / f"inv_{n:02d}.pdf"), pagesize=A4)
            c.setFont("Courier", 9)
            y = 800
            for line in text.splitlines():
                c.drawString(40, y, line)
                y -= 12
            c.save()
        except ImportError:
            pass
    print(f"Generated {len(SAMPLES)} samples in {OUT}")
