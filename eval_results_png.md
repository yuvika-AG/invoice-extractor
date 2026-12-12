# Evaluation (gemini, png, 1 documents)

## Field-level accuracy

| Field | Accuracy |
|---|---|
| vendor | 100.0% |
| invoice_number | 100.0% |
| date | 100.0% |
| currency | 100.0% |
| subtotal | 100.0% |
| tax | 100.0% |
| total | 100.0% |
| line_items | 100.0% |
| **overall** | **100.0%** |

## Accuracy by layout

| Layout | Accuracy |
|---|---|
| template_image | 100.0% |

## Validator on arithmetic errors

- Erroneous documents caught: 0/0
- Clean documents falsely flagged: 0/1

## Per-document results

| Doc | Layout | Fields correct | Wrong fields | Type | Validator |
|---|---|---|---|---|---|
| inv_16 | template_image | 8/8 | - | clean | not flagged |
