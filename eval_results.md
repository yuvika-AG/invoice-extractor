# Evaluation (gemini, txt, 15 documents)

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
| classic | 100.0% |
| receipt | 100.0% |
| service | 100.0% |
| table | 100.0% |

## Validator on arithmetic errors

- Erroneous documents caught: 4/4
- Clean documents falsely flagged: 0/11

## Per-document results

| Doc | Layout | Fields correct | Wrong fields | Type | Validator |
|---|---|---|---|---|---|
| inv_01 | classic | 8/8 | - | clean | not flagged |
| inv_02 | classic | 8/8 | - | clean | not flagged |
| inv_03 | classic | 8/8 | - | clean | not flagged |
| inv_04 | receipt | 8/8 | - | clean | not flagged |
| inv_05 | receipt | 8/8 | - | clean | not flagged |
| inv_06 | table | 8/8 | - | clean | not flagged |
| inv_07 | table | 8/8 | - | clean | not flagged |
| inv_08 | service | 8/8 | - | clean | not flagged |
| inv_09 | service | 8/8 | - | clean | not flagged |
| inv_10 | classic | 8/8 | - | clean | not flagged |
| inv_11 | table | 8/8 | - | clean | not flagged |
| inv_12 | classic | 8/8 | - | ERROR DOC | flagged |
| inv_13 | table | 8/8 | - | ERROR DOC | flagged |
| inv_14 | receipt | 8/8 | - | ERROR DOC | flagged |
| inv_15 | service | 8/8 | - | ERROR DOC | flagged |
