"""Field-level accuracy benchmark across the sample layouts.

Usage:
    python eval.py                      # .txt samples, provider from .env
    python eval.py --provider heuristic # offline regex baseline
    python eval.py --ext pdf            # PDF copies
    python eval.py --ext png            # image samples (also jpg, jpeg, webp)

Samples without a file in the chosen format are skipped, so you can mix
formats (e.g. 15 synthetic .txt files plus a few real .png photos).

Scores each field against samples/ground_truth/*.json (ground truth = what is
printed on the document). Also measures whether the validator flagged the
deliberately wrong documents, and whether it falsely flagged clean ones.
Writes eval_results.md.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()
from app.extractor import ExtractionError, extract  # noqa: E402
from app.validator import validate  # noqa: E402

ROOT = Path(__file__).resolve().parent
FIELDS = ["vendor", "invoice_number", "date", "currency", "subtotal", "tax", "total", "line_items"]
MATH_CODES = {"LINE_MATH", "SUBTOTAL_MISMATCH", "TOTAL_MISMATCH"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def num_eq(a, b):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= 0.01


def score(pred, gt):
    items_ok = (len(pred.line_items) == len(gt["line_items"]) and all(
        num_eq(p.amount, g["amount"]) for p, g in zip(pred.line_items, gt["line_items"])))
    return {
        "vendor": norm(pred.vendor) == norm(gt["vendor"]),
        "invoice_number": norm(pred.invoice_number) == norm(gt["invoice_number"]),
        "date": pred.date == gt["date"],
        "currency": (pred.currency or "") == gt["currency"],
        "subtotal": num_eq(pred.subtotal, gt["subtotal"]),
        "tax": num_eq(pred.tax, gt["tax"]),
        "total": num_eq(pred.total, gt["total"]),
        "line_items": items_ok,
    }


def run_extraction(doc: Path, ext: str, provider):
    """Read the sample in the requested format and run the extractor."""
    if ext == "txt":
        return extract("text", text=doc.read_text(encoding="utf-8"), provider=provider)
    if ext == "pdf":
        return extract("pdf", data=doc.read_bytes(), provider=provider)
    kind = "jpeg" if ext in ("jpg", "jpeg") else ext
    return extract(kind, data=doc.read_bytes(), provider=provider)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default=None)
    ap.add_argument("--ext", default="txt", choices=["txt", "pdf", "png", "jpg", "jpeg", "webp"])
    args = ap.parse_args()

    per_field, per_layout, rows = defaultdict(list), defaultdict(list), []
    tp = fn = fp = tn = 0
    provider_used = None
    for gt_path in sorted((ROOT / "samples" / "ground_truth").glob("*.json")):
        gt = json.loads(gt_path.read_text())
        doc = ROOT / "samples" / f"{gt['file']}.{args.ext}"
        if not doc.exists():  # this sample has no file in the chosen format
            continue
        try:
            data, provider_used = run_extraction(doc, args.ext, args.provider)
        except ExtractionError as e:
            print(f"{gt['file']}: extraction failed: {e}", file=sys.stderr)
            continue
        review = validate(data)
        s = score(review.data, gt)
        for f, ok in s.items():
            per_field[f].append(ok)
            per_layout[gt["layout"]].append(ok)
        flagged = any(f.code in MATH_CODES for f in review.flags)
        if gt["expect_flag"]:
            tp, fn = tp + flagged, fn + (not flagged)
        else:
            fp, tn = fp + flagged, tn + (not flagged)
        wrong = [f for f, ok in s.items() if not ok]
        rows.append((gt["file"], gt["layout"], f"{sum(s.values())}/{len(s)}", ", ".join(wrong) or "-",
                     "ERROR DOC" if gt["expect_flag"] else "clean", "flagged" if flagged else "not flagged"))

    if not rows:
        print(f"No samples found for .{args.ext}. Check samples/ and samples/ground_truth/.", file=sys.stderr)
        sys.exit(1)

    pct = lambda xs: f"{100 * sum(xs) / len(xs):.1f}%" if xs else "n/a"
    out = [f"# Evaluation ({provider_used}, {args.ext}, {len(rows)} documents)\n", "## Field-level accuracy\n",
           "| Field | Accuracy |", "|---|---|"]
    out += [f"| {f} | {pct(per_field[f])} |" for f in FIELDS]
    allv = [v for xs in per_field.values() for v in xs]
    out += [f"| **overall** | **{pct(allv)}** |", "", "## Accuracy by layout\n", "| Layout | Accuracy |", "|---|---|"]
    out += [f"| {l} | {pct(v)} |" for l, v in sorted(per_layout.items())]
    out += ["", "## Validator on arithmetic errors\n",
            f"- Erroneous documents caught: {tp}/{tp + fn}", f"- Clean documents falsely flagged: {fp}/{fp + tn}", "",
            "## Per-document results\n", "| Doc | Layout | Fields correct | Wrong fields | Type | Validator |", "|---|---|---|---|---|---|"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    text = "\n".join(out) + "\n"
    print(text)
    (ROOT / f"eval_results_{args.ext}.md").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()