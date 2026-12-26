"""Unit and CLI integration tests for CLI Personal Finance Tracker."""

from __future__ import annotations

import contextlib
from decimal import Decimal
import io
from pathlib import Path
import tempfile
import unittest

from finance_tracker.analytics import compute_monthly_summary, evaluate_budget_status
from finance_tracker.cli import main, seed_demo_data
from finance_tracker.models import Budget, Transaction
from finance_tracker.storage import FinanceStore, StorageError


class FinanceTrackerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.store_path = Path(self.tmpdir.name) / "finance_data.json"
        self.store = FinanceStore(self.store_path)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_transaction_validation_and_decimal_precision(self) -> None:
        tx = Transaction.create("expense", " Groceries ", "19.995", "Milk", tx_date="2026-12-10")
        self.assertEqual(tx.category, "groceries")
        self.assertEqual(tx.amount, Decimal("20.00"))
        self.assertEqual(tx.month, "2026-12")

        with self.assertRaises(ValueError):
            Transaction.create("expense", "food", "-5.00")
        with self.assertRaises(ValueError):
            Transaction.create("invalid", "food", "5.00")
        with self.assertRaises(ValueError):
            Transaction.create("expense", "food", "5.00", tx_date="not-a-date")

    def test_add_list_delete_and_monthly_summary(self) -> None:
        t1 = self.store.add_transaction(Transaction.create("income", "salary", "1000.00", "Pay", "2026-12-01"))
        t2 = self.store.add_transaction(Transaction.create("expense", "groceries", "200.10", "Food", "2026-12-03"))
        self.store.add_transaction(Transaction.create("expense", "dining", "50.20", "Lunch", "2026-12-04"))
        self.store.add_transaction(Transaction.create("expense", "dining", "100.00", "Old", "2026-11-28"))

        dec_txs = self.store.list_transactions(month="2026-12")
        self.assertEqual(len(dec_txs), 3)
        self.assertEqual(len(self.store.list_transactions(category="dining")), 2)

        summary = compute_monthly_summary("2026-12", self.store.list_transactions(), self.store.list_budgets())
        self.assertEqual(summary.total_income, Decimal("1000.00"))
        self.assertEqual(summary.total_expense, Decimal("250.30"))
        self.assertEqual(summary.net, Decimal("749.70"))
        self.assertEqual(summary.savings_rate, Decimal("75.0"))

        self.assertTrue(self.store.delete_transaction(t2.id))
        self.assertFalse(self.store.delete_transaction("missing1"))
        self.assertEqual(len(self.store.list_transactions(month="2026-12")), 2)
        self.assertIn(t1.id, {t.id for t in self.store.list_transactions()})

    def test_budget_statuses_ok_warning_exceeded(self) -> None:
        self.store.set_budget(Budget("2026-12", "transport", "100.00"))
        self.store.set_budget(Budget("2026-12", "dining", "100.00"))
        self.store.set_budget(Budget("2026-12", "entertainment", "50.00"))

        txs = [
            Transaction.create("expense", "transport", "40.00", tx_date="2026-12-01"),
            Transaction.create("expense", "dining", "85.00", tx_date="2026-12-02"),
            Transaction.create("expense", "entertainment", "60.00", tx_date="2026-12-03"),
        ]
        statuses = {s.category: s for s in evaluate_budget_status("2026-12", self.store.list_budgets(), txs)}
        self.assertEqual(statuses["transport"].status, "OK")
        self.assertEqual(statuses["dining"].status, "WARNING")
        self.assertEqual(statuses["entertainment"].status, "EXCEEDED")
        self.assertEqual(statuses["entertainment"].remaining, Decimal("-10.00"))

    def test_csv_export_import_round_trip(self) -> None:
        self.store.add_transaction(Transaction.create("income", "salary", "500.00", "Bonus", "2026-12-01"))
        self.store.add_transaction(Transaction.create("expense", "books", "35.50", "Python book", "2026-12-05"))

        csv_file = Path(self.tmpdir.name) / "export.csv"
        exported = self.store.export_csv(csv_file)
        self.assertEqual(exported, 2)

        # Duplicate re-import should skip both
        imported, skipped = self.store.import_csv(csv_file)
        self.assertEqual((imported, skipped), (0, 2))

        # Fresh store imports both cleanly
        other_store = FinanceStore(Path(self.tmpdir.name) / "other.json")
        imported2, skipped2 = other_store.import_csv(csv_file)
        self.assertEqual((imported2, skipped2), (2, 0))
        self.assertEqual(len(other_store.list_transactions()), 2)

    def test_corrupted_json_raises_storage_error(self) -> None:
        self.store_path.write_text("{broken json", encoding="utf-8")
        with self.assertRaises(StorageError):
            self.store.list_transactions()

    def test_cli_seed_demo_and_summary(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            rc1 = main(["--data-file", str(self.store_path), "seed-demo", "--month", "2026-12"])
            rc2 = main(["--data-file", str(self.store_path), "summary", "--month", "2026-12"])
        self.assertEqual(rc1, 0)
        self.assertEqual(rc2, 0)
        output = stdout.getvalue()
        self.assertIn("Personal Finance Summary: 2026-12", output)
        self.assertIn("EXCEEDED", output)
        self.assertIn("WARNING", output)

    def test_seed_demo_helper(self) -> None:
        tx_count, b_count = seed_demo_data(self.store, month="2026-12")
        self.assertGreater(tx_count, 5)
        self.assertGreater(b_count, 2)


if __name__ == "__main__":
    unittest.main()
