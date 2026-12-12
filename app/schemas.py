"""Pydantic data contract shared by the extractor, validator and API."""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def to_number(value):
    """Coerce '1,234.50', '$12', 'Rs. 99' or 12 into a float; None if impossible."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = re.search(r"-?\d+(?:\.\d+)?", value.replace(",", ""))  # first number; ignores 'Rs.' / '$'
        return float(m.group()) if m else None
    return None


class LineItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    description: str = ""
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None

    @field_validator("quantity", "unit_price", "amount", mode="before")
    @classmethod
    def _num(cls, v):
        return to_number(v)

    @field_validator("description", mode="before")
    @classmethod
    def _desc(cls, v):
        return "" if v is None else str(v).strip()[:300]


class InvoiceData(BaseModel):
    """The fixed JSON schema every extraction must conform to."""

    model_config = ConfigDict(extra="ignore")

    vendor: Optional[str] = None
    invoice_number: Optional[str] = None
    date: Optional[str] = Field(None, description="YYYY-MM-DD when parseable")
    currency: Optional[str] = Field(None, description="ISO 4217 code, e.g. INR, USD")
    line_items: list[LineItem] = Field(default_factory=list, max_length=200)
    subtotal: Optional[float] = None
    discount: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    confidence: Literal["high", "medium", "low"] = "medium"
    notes: Optional[str] = None

    @field_validator("subtotal", "discount", "tax", "total", mode="before")
    @classmethod
    def _num(cls, v):
        return to_number(v)

    @field_validator("vendor", "invoice_number", "date", "notes", mode="before")
    @classmethod
    def _str(cls, v):
        if v is None:
            return None
        v = str(v).strip()
        return v[:300] or None

    @field_validator("currency", mode="before")
    @classmethod
    def _cur(cls, v):
        if v is None:
            return None
        v = str(v).strip().upper()
        return v[:8] or None

    @field_validator("confidence", mode="before")
    @classmethod
    def _conf(cls, v):
        v = str(v).strip().lower() if v is not None else "medium"
        return v if v in ("high", "medium", "low") else "medium"


class ValidationFlag(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"]
    field: Optional[str] = None  # e.g. "total" or "line_items.2.amount"
    message: str


class ReviewResult(BaseModel):
    data: InvoiceData
    flags: list[ValidationFlag]
    needs_review: bool


class ExtractionResult(ReviewResult):
    source_type: str
    provider: str
