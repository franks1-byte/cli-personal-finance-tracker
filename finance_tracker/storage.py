"""JSON persistence and CSV import/export storage for finance data."""

from __future__ import annotations

import csv
import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Iterable

from .models import Budget, Transaction, normalize_category, parse_month

logger = logging.getLogger(__name__)

CSV_FIELDNAMES = ["id", "date", "tx_type", "category", "amount", "description"]


class StorageError(RuntimeError):
    """Raised when persistent storage cannot be read or written."""


class FinanceStore:
    """Stores transactions and budgets atomically in a JSON file."""

    def __init__(self, path: str | Path = "finance_data.json") -> None:
        self.path = Path(path)

    def _default_payload(self) -> dict[str, list[dict[str, str]]]:
        return {"transactions": [], "budgets": []}

    def load_raw(self) -> dict[str, list[dict[str, str]]]:
        if not self.path.exists():
            return self._default_payload()
        try:
            with self.path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise StorageError(f"Corrupted JSON store at {self.path}: {exc}") from exc
        except OSError as exc:
            raise StorageError(f"Failed to read store {self.path}: {exc}") from exc

        if not isinstance(data, dict):
            raise StorageError(f"Invalid store format in {self.path}: expected JSON object.")
        return {
            "transactions": list(data.get("transactions", [])),
            "budgets": list(data.get("budgets", [])),
        }

    def save_all(
        self,
        transactions: Iterable[Transaction],
        budgets: Iterable[Budget],
    ) -> None:
        payload = {
            "transactions": [tx.to_dict() for tx in transactions],
            "budgets": [b.to_dict() for b in budgets],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=str(self.path.parent),
                prefix=".finance_",
                suffix=".tmp",
                delete=False,
            ) as tmp:
                json.dump(payload, tmp, indent=2)
                tmp.write("\n")
                tmp_path = tmp.name
            os.replace(tmp_path, self.path)
            logger.debug("Saved %d transactions and %d budgets to %s", len(payload["transactions"]), len(payload["budgets"]), self.path)
        except OSError as exc:
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise StorageError(f"Failed to write store {self.path}: {exc}") from exc

    def list_transactions(
        self,
        month: str | None = None,
        category: str | None = None,
        tx_type: str | None = None,
    ) -> list[Transaction]:
        raw = self.load_raw()
        txs = [Transaction.from_dict(item) for item in raw["transactions"]]
        if month:
            target_month = parse_month(month)
            txs = [t for t in txs if t.month == target_month]
        if category:
            target_cat = normalize_category(category)
            txs = [t for t in txs if t.category == target_cat]
        if tx_type:
            target_type = tx_type.strip().lower()
            txs = [t for t in txs if t.tx_type == target_type]
        return sorted(txs, key=lambda t: (t.date, t.id), reverse=True)

    def add_transaction(self, tx: Transaction) -> Transaction:
        txs = self.list_transactions()
        budgets = self.list_budgets()
        txs.append(tx)
        self.save_all(txs, budgets)
        return tx

    def delete_transaction(self, tx_id: str) -> bool:
        txs = self.list_transactions()
        budgets = self.list_budgets()
        remaining = [t for t in txs if t.id != tx_id]
        if len(remaining) == len(txs):
            return False
        self.save_all(remaining, budgets)
        return True

    def list_budgets(self, month: str | None = None) -> list[Budget]:
        raw = self.load_raw()
        budgets = [Budget.from_dict(item) for item in raw["budgets"]]
        if month:
            target_month = parse_month(month)
            budgets = [b for b in budgets if b.month == target_month]
        return sorted(budgets, key=lambda b: (b.month, b.category))

    def set_budget(self, budget: Budget) -> Budget:
        txs = self.list_transactions()
        budgets = [
            b
            for b in self.list_budgets()
            if not (b.month == budget.month and b.category == budget.category)
        ]
        budgets.append(budget)
        self.save_all(txs, budgets)
        return budget

    def export_csv(self, csv_path: str | Path, month: str | None = None) -> int:
        out = Path(csv_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        txs = self.list_transactions(month=month)
        with out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_FIELDNAMES)
            writer.writeheader()
            for tx in txs:
                writer.writerow(tx.to_dict())
        return len(txs)

    def import_csv(self, csv_path: str | Path) -> tuple[int, int]:
        """Import transactions from CSV. Returns (imported_count, skipped_count)."""
        src = Path(csv_path)
        if not src.exists():
            raise FileNotFoundError(f"CSV file not found: {src}")

        existing = self.list_transactions()
        existing_ids = {t.id for t in existing}
        budgets = self.list_budgets()
        imported = 0
        skipped = 0

        with src.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                try:
                    tx_id = (row.get("id") or "").strip()
                    if tx_id and tx_id in existing_ids:
                        skipped += 1
                        continue
                    if tx_id:
                        tx = Transaction.from_dict(
                            {
                                "id": tx_id,
                                "date": row["date"],
                                "tx_type": row["tx_type"],
                                "category": row["category"],
                                "amount": row["amount"],
                                "description": row.get("description", ""),
                            }
                        )
                    else:
                        tx = Transaction.create(
                            tx_type=row["tx_type"],
                            category=row["category"],
                            amount=row["amount"],
                            description=row.get("description", ""),
                            tx_date=row["date"],
                        )
                    existing.append(tx)
                    existing_ids.add(tx.id)
                    imported += 1
                except (KeyError, ValueError) as exc:
                    logger.warning("Skipping invalid CSV row %s: %s", row, exc)
                    skipped += 1

        if imported:
            self.save_all(existing, budgets)
        return imported, skipped
