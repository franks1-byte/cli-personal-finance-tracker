"""Command-line interface for the Personal Finance Tracker."""

from __future__ import annotations

import argparse
from datetime import date as dt_date
import logging
import sys
from typing import Sequence

from .analytics import compute_monthly_summary, evaluate_budget_status, format_summary_report
from .models import Budget, Transaction, parse_month
from .storage import FinanceStore, StorageError

logger = logging.getLogger(__name__)


def current_month() -> str:
    return dt_date.today().strftime("%Y-%m")


def seed_demo_data(store: FinanceStore, month: str | None = None) -> tuple[int, int]:
    """Populate the store with realistic sample entries for the given month."""
    target_month = parse_month(month) if month else current_month()
    entries = [
        ("income", "salary", "3200.00", "Monthly paycheck", f"{target_month}-01"),
        ("income", "freelance", "450.00", "Landing page build", f"{target_month}-12"),
        ("expense", "rent", "1100.00", "Apartment rent", f"{target_month}-02"),
        ("expense", "groceries", "285.40", "Weekly supermarket run", f"{target_month}-05"),
        ("expense", "groceries", "162.85", "Produce & pantry", f"{target_month}-15"),
        ("expense", "utilities", "118.20", "Electricity & internet", f"{target_month}-07"),
        ("expense", "transport", "74.50", "Transit pass & rides", f"{target_month}-10"),
        ("expense", "dining", "96.30", "Coffee & dinners out", f"{target_month}-18"),
        ("expense", "entertainment", "49.99", "Streaming & cinema", f"{target_month}-20"),
    ]
    budgets = [
        ("groceries", "500.00"),
        ("dining", "100.00"),
        ("transport", "120.00"),
        ("entertainment", "40.00"),
    ]
    for tx_type, category, amount, desc, tx_date in entries:
        store.add_transaction(
            Transaction.create(tx_type=tx_type, category=category, amount=amount, description=desc, tx_date=tx_date)
        )
    for category, limit in budgets:
        store.set_budget(Budget(month=target_month, category=category, limit=limit))
    return len(entries), len(budgets)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="finance_tracker",
        description="CLI Personal Finance Tracker — log income/expenses, track budgets, and inspect reports.",
    )
    parser.add_argument(
        "--data-file",
        default="finance_data.json",
        help="Path to the JSON data store (default: finance_data.json).",
    )
    parser.add_argument(
        "--currency",
        default="$",
        help="Currency symbol for display (default: $).",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_add = sub.add_parser("add", help="Add an expense or income transaction.")
    p_add.add_argument("tx_type", choices=["expense", "income"])
    p_add.add_argument("category", help="Category name (e.g. groceries, rent, salary).")
    p_add.add_argument("amount", help="Positive monetary amount.")
    p_add.add_argument("-d", "--description", default="", help="Optional memo.")
    p_add.add_argument("--date", default=None, help="Transaction date YYYY-MM-DD (default: today).")

    p_list = sub.add_parser("list", help="List recorded transactions.")
    p_list.add_argument("--month", default=None, help="Filter by YYYY-MM.")
    p_list.add_argument("--category", default=None, help="Filter by category.")
    p_list.add_argument("--type", dest="tx_type", choices=["expense", "income"], default=None)

    p_del = sub.add_parser("delete", help="Delete a transaction by ID.")
    p_del.add_argument("tx_id", help="8-character transaction ID.")

    p_budget = sub.add_parser("budget", help="Manage monthly category budgets.")
    budget_sub = p_budget.add_subparsers(dest="budget_cmd", required=True)
    p_bset = budget_sub.add_parser("set", help="Set a monthly category budget.")
    p_bset.add_argument("category")
    p_bset.add_argument("limit")
    p_bset.add_argument("--month", default=None, help="Month YYYY-MM (default: current month).")
    p_bstatus = budget_sub.add_parser("status", help="Show budget utilization and alerts.")
    p_bstatus.add_argument("--month", default=None, help="Month YYYY-MM (default: current month).")

    p_summary = sub.add_parser("summary", help="Show monthly financial summary & ASCII chart.")
    p_summary.add_argument("--month", default=None, help="Month YYYY-MM (default: current month).")

    p_exp = sub.add_parser("export-csv", help="Export transactions to a CSV file.")
    p_exp.add_argument("output", help="Destination CSV path.")
    p_exp.add_argument("--month", default=None, help="Optional YYYY-MM filter.")

    p_imp = sub.add_parser("import-csv", help="Import transactions from a CSV file.")
    p_imp.add_argument("input", help="Source CSV path.")

    p_seed = sub.add_parser("seed-demo", help="Seed sample transactions and budgets.")
    p_seed.add_argument("--month", default=None, help="Month YYYY-MM (default: current month).")

    sub.add_parser("interactive", help="Launch interactive REPL menu.")
    return parser


def _print_transactions(txs: list[Transaction], currency: str) -> None:
    if not txs:
        print("No matching transactions found.")
        return
    print(f"{'ID':<10} {'DATE':<12} {'TYPE':<8} {'CATEGORY':<14} {'AMOUNT':>12}  DESCRIPTION")
    print("-" * 74)
    for tx in txs:
        sign = "-" if tx.tx_type == "expense" else "+"
        print(
            f"{tx.id:<10} {tx.date:<12} {tx.tx_type:<8} {tx.category:<14} "
            f"{sign}{currency}{tx.amount:>10,.2f}  {tx.description}"
        )


def _run_interactive(store: FinanceStore, currency: str) -> int:
    print("Personal Finance Tracker (Interactive Mode). Type 'quit' to exit.")
    while True:
        print("\nOptions: [1] Add Expense  [2] Add Income  [3] List  [4] Summary  [5] Set Budget  [6] Quit")
        try:
            choice = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            return 0
        if choice in {"6", "q", "quit", "exit"}:
            print("Goodbye!")
            return 0
        try:
            if choice in {"1", "2"}:
                tx_type = "expense" if choice == "1" else "income"
                category = input("Category: ").strip()
                amount = input("Amount: ").strip()
                desc = input("Description (optional): ").strip()
                tx = store.add_transaction(Transaction.create(tx_type, category, amount, desc))
                print(f"Added {tx.tx_type} {tx.id}: {currency}{tx.amount:,.2f} ({tx.category})")
            elif choice == "3":
                _print_transactions(store.list_transactions(), currency)
            elif choice == "4":
                month = input(f"Month [{current_month()}]: ").strip() or current_month()
                summary = compute_monthly_summary(month, store.list_transactions(), store.list_budgets())
                print(format_summary_report(summary, currency=currency))
            elif choice == "5":
                month = input(f"Month [{current_month()}]: ").strip() or current_month()
                category = input("Category: ").strip()
                limit = input("Limit: ").strip()
                b = store.set_budget(Budget(month=month, category=category, limit=limit))
                print(f"Set budget for {b.category} ({b.month}): {currency}{b.limit:,.2f}")
            else:
                print("Unknown option. Enter 1-6.")
        except ValueError as exc:
            print(f"Error: {exc}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )
    store = FinanceStore(args.data_file)
    currency = args.currency

    try:
        if args.command == "add":
            tx = store.add_transaction(
                Transaction.create(
                    tx_type=args.tx_type,
                    category=args.category,
                    amount=args.amount,
                    description=args.description,
                    tx_date=args.date,
                )
            )
            print(f"Added {tx.tx_type} [{tx.id}] on {tx.date}: {currency}{tx.amount:,.2f} ({tx.category})")
            if tx.tx_type == "expense":
                statuses = evaluate_budget_status(tx.month, store.list_budgets(tx.month), store.list_transactions(tx.month))
                for bs in statuses:
                    if bs.category == tx.category and bs.status != "OK":
                        print(
                            f"ALERT [{bs.status}]: {bs.category} budget is at {bs.percent_used:.1f}% "
                            f"({currency}{bs.spent:,.2f} / {currency}{bs.limit:,.2f})"
                        )
            return 0

        if args.command == "list":
            _print_transactions(
                store.list_transactions(month=args.month, category=args.category, tx_type=args.tx_type),
                currency,
            )
            return 0

        if args.command == "delete":
            if store.delete_transaction(args.tx_id):
                print(f"Deleted transaction {args.tx_id}.")
                return 0
            print(f"Transaction {args.tx_id} not found.", file=sys.stderr)
            return 1

        if args.command == "budget":
            month = parse_month(args.month) if args.month else current_month()
            if args.budget_cmd == "set":
                b = store.set_budget(Budget(month=month, category=args.category, limit=args.limit))
                print(f"Budget set: {b.month} | {b.category} -> {currency}{b.limit:,.2f}")
                return 0
            statuses = evaluate_budget_status(month, store.list_budgets(month), store.list_transactions(month))
            if not statuses:
                print(f"No budgets set for {month}.")
                return 0
            for bs in statuses:
                print(
                    f"[{bs.status:<8}] {bs.category:<14} {currency}{bs.spent:,.2f} / {currency}{bs.limit:,.2f} "
                    f"({bs.percent_used:.1f}% | remaining {currency}{bs.remaining:,.2f})"
                )
            return 0

        if args.command == "summary":
            month = parse_month(args.month) if args.month else current_month()
            summary = compute_monthly_summary(month, store.list_transactions(), store.list_budgets())
            print(format_summary_report(summary, currency=currency))
            return 0

        if args.command == "export-csv":
            count = store.export_csv(args.output, month=args.month)
            print(f"Exported {count} transactions to {args.output}.")
            return 0

        if args.command == "import-csv":
            imported, skipped = store.import_csv(args.input)
            print(f"Imported {imported} transactions ({skipped} skipped) from {args.input}.")
            return 0

        if args.command == "seed-demo":
            tx_count, b_count = seed_demo_data(store, month=args.month)
            print(f"Seeded {tx_count} demo transactions and {b_count} budgets.")
            return 0

        if args.command == "interactive":
            return _run_interactive(store, currency)

    except (ValueError, FileNotFoundError, StorageError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0
