"""Domain models and validation for the CLI Personal Finance Tracker."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date as dt_date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
import uuid

VALID_TX_TYPES = ("expense", "income")
QUANT = Decimal("0.01")


def parse_amount(value: str | int | float | Decimal) -> Decimal:
    """Parse and validate a strictly positive monetary amount."""
    try:
        dec = Decimal(str(value)).quantize(QUANT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid monetary amount: {value!r}") from exc
    if dec <= Decimal("0"):
        raise ValueError(f"Amount must be greater than zero, got {dec}")
    return dec


def parse_date(value: str) -> str:
    """Validate ISO YYYY-MM-DD date string."""
    cleaned = value.strip()
    try:
        parsed = dt_date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"Date must be in YYYY-MM-DD format, got {value!r}") from exc
    return parsed.isoformat()


def parse_month(value: str) -> str:
    """Validate YYYY-MM month string."""
    cleaned = value.strip()
    if len(cleaned) != 7 or cleaned[4] != "-":
        raise ValueError(f"Month must be in YYYY-MM format, got {value!r}")
    try:
        dt_date.fromisoformat(f"{cleaned}-01")
    except ValueError as exc:
        raise ValueError(f"Month must be in YYYY-MM format, got {value!r}") from exc
    return cleaned


def normalize_category(value: str) -> str:
    """Normalize category name consistently."""
    cleaned = value.strip().lower()
    if not cleaned:
        raise ValueError("Category cannot be empty.")
    return cleaned


@dataclass(frozen=True)
class Transaction:
    """Represents a single expense or income entry."""

    id: str
    date: str
    tx_type: str
    category: str
    amount: Decimal
    description: str = ""

    def __post_init__(self) -> None:
        if not self.id or not self.id.strip():
            raise ValueError("Transaction id cannot be empty.")
        object.__setattr__(self, "date", parse_date(self.date))
        tx_type = self.tx_type.strip().lower()
        if tx_type not in VALID_TX_TYPES:
            raise ValueError(f"tx_type must be one of {VALID_TX_TYPES}, got {self.tx_type!r}")
        object.__setattr__(self, "tx_type", tx_type)
        object.__setattr__(self, "category", normalize_category(self.category))
        object.__setattr__(self, "amount", parse_amount(self.amount))
        object.__setattr__(self, "description", self.description.strip())

    @classmethod
    def create(
        cls,
        tx_type: str,
        category: str,
        amount: str | int | float | Decimal,
        description: str = "",
        tx_date: str | None = None,
    ) -> "Transaction":
        return cls(
            id=uuid.uuid4().hex[:8],
            date=tx_date or dt_date.today().isoformat(),
            tx_type=tx_type,
            category=category,
            amount=parse_amount(amount),
            description=description,
        )

    @property
    def month(self) -> str:
        return self.date[:7]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "date": self.date,
            "tx_type": self.tx_type,
            "category": self.category,
            "amount": f"{self.amount:.2f}",
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Transaction":
        return cls(
            id=str(data["id"]),
            date=str(data["date"]),
            tx_type=str(data["tx_type"]),
            category=str(data["category"]),
            amount=parse_amount(data["amount"]),
            description=str(data.get("description", "")),
        )


@dataclass(frozen=True)
class Budget:
    """Represents a monthly spending limit for a category."""

    month: str
    category: str
    limit: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "month", parse_month(self.month))
        object.__setattr__(self, "category", normalize_category(self.category))
        object.__setattr__(self, "limit", parse_amount(self.limit))

    def to_dict(self) -> dict[str, Any]:
        return {
            "month": self.month,
            "category": self.category,
            "limit": f"{self.limit:.2f}",
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Budget":
        return cls(
            month=str(data["month"]),
            category=str(data["category"]),
            limit=parse_amount(data["limit"]),
        )
