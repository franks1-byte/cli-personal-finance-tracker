# CLI Personal Finance Tracker

A zero-dependency Python command-line tool to log daily income and expenses, enforce monthly category budgets with warning/overspend alerts, import/export CSV files, and view ASCII spending breakdowns.

## Features

- **Exact `Decimal` accounting** — avoids floating-point rounding drift.
- **Atomic JSON storage** — writes safely via temp file + atomic `os.replace`.
- **Monthly budgets & alerts** — flags categories at `OK`, `WARNING` (`>= 80%`), and `EXCEEDED` (`> 100%`).
- **ASCII bar charts** — instant category spending overview in your terminal.
- **CSV export & import** — deduplicates by transaction ID and validates rows.
- **Interactive mode** — quick menu REPL alongside scriptable subcommands.
- **Built-in demo data** — `seed-demo` populates a realistic month immediately.

## Setup

Requires Python 3.10+ (standard library only — no `pip install` needed).

```bash
git clone https://github.com/franks1-byte/cli-personal-finance-tracker.git
cd cli-personal-finance-tracker
```

## Usage

```bash
# Seed sample data for quick exploration
python -m finance_tracker seed-demo

# Log income and expenses
python -m finance_tracker add income salary 3200 -d "December paycheck"
python -m finance_tracker add expense groceries 84.50 -d "Supermarket"

# Set budgets and check utilization
python -m finance_tracker budget set groceries 500
python -m finance_tracker budget status

# List transactions (supports --month, --category, --type)
python -m finance_tracker list --month 2026-12 --type expense

# Monthly summary with ASCII category bar chart
python -m finance_tracker summary --month 2026-12

# CSV export / import
python -m finance_tracker export-csv transactions.csv
python -m finance_tracker import-csv transactions.csv

# Launch interactive menu
python -m finance_tracker interactive
```

Use `--data-file path/to/file.json` to target a different store and `--currency ₱` (or any symbol) to customize display.

## Testing

```bash
python -m unittest discover -s tests -v
```
