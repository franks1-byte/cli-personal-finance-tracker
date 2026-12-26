"""Analytics, budget status evaluation, and ASCII chart formatting."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

from .models import Budget, QUANT, Transaction

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class BudgetStatus:
    month: str
    category: str
    limit: Decimal
    spent: Decimal
    remaining: Decimal
    percent_used: Decimal
    status: str  # "OK" | "WARNING" | "EXCEEDED"


@dataclass(frozen=True)
class MonthlySummary:
    month: str
    total_income: Decimal
    total_expense: Decimal
    net: Decimal
    savings_rate: Decimal
    expense_by_category: dict[str, Decimal]
    income_by_category: dict[str, Decimal]
    budget_statuses: list[BudgetStatus]
    transaction_count: int


def evaluate_budget_status(
    month: str,
    budgets: Iterable[Budget],
    transactions: Iterable[Transaction],
) -> list[BudgetStatus]:
    spent_map: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for tx in transactions:
        if tx.month == month and tx.tx_type == "expense":
            spent_map[tx.category] += tx.amount

    statuses: list[BudgetStatus] = []
    for budget in sorted((b for b in budgets if b.month == month), key=lambda b: b.category):
        spent = spent_map[budget.category].quantize(QUANT, rounding=ROUND_HALF_UP)
        remaining = (budget.limit - spent).quantize(QUANT, rounding=ROUND_HALF_UP)
        pct = ((spent / budget.limit) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        if spent > budget.limit:
            state = "EXCEEDED"
        elif pct >= Decimal("80.0"):
            state = "WARNING"
        else:
            state = "OK"
        statuses.append(
            BudgetStatus(
                month=month,
                category=budget.category,
                limit=budget.limit,
                spent=spent,
                remaining=remaining,
                percent_used=pct,
                status=state,
            )
        )
    return statuses


def compute_monthly_summary(
    month: str,
    transactions: Iterable[Transaction],
    budgets: Iterable[Budget],
) -> MonthlySummary:
    month_txs = [t for t in transactions if t.month == month]
    expense_by_cat: dict[str, Decimal] = defaultdict(lambda: ZERO)
    income_by_cat: dict[str, Decimal] = defaultdict(lambda: ZERO)
    total_income = ZERO
    total_expense = ZERO

    for tx in month_txs:
        if tx.tx_type == "income":
            total_income += tx.amount
            income_by_cat[tx.category] += tx.amount
        else:
            total_expense += tx.amount
            expense_by_cat[tx.category] += tx.amount

    total_income = total_income.quantize(QUANT, rounding=ROUND_HALF_UP)
    total_expense = total_expense.quantize(QUANT, rounding=ROUND_HALF_UP)
    net = (total_income - total_expense).quantize(QUANT, rounding=ROUND_HALF_UP)
    if total_income > ZERO:
        savings_rate = ((net / total_income) * Decimal("100")).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
    else:
        savings_rate = Decimal("0.0")

    sorted_expenses = dict(sorted(expense_by_cat.items(), key=lambda kv: kv[1], reverse=True))
    sorted_income = dict(sorted(income_by_cat.items(), key=lambda kv: kv[1], reverse=True))
    statuses = evaluate_budget_status(month, budgets, month_txs)

    return MonthlySummary(
        month=month,
        total_income=total_income,
        total_expense=total_expense,
        net=net,
        savings_rate=savings_rate,
        expense_by_category=sorted_expenses,
        income_by_category=sorted_income,
        budget_statuses=statuses,
        transaction_count=len(month_txs),
    )


def format_ascii_bar_chart(category_totals: dict[str, Decimal], width: int = 24, currency: str = "$") -> str:
    """Render an ASCII horizontal bar chart for category totals."""
    if not category_totals:
        return "  (no expenses recorded)"
    max_val = max(category_totals.values())
    total = sum(category_totals.values(), ZERO)
    label_width = max(len(cat) for cat in category_totals)
    lines: list[str] = []
    for category, amount in category_totals.items():
        bar_len = int((amount / max_val) * width) if max_val > ZERO else 0
        bar_len = max(bar_len, 1) if amount > ZERO else 0
        pct = ((amount / total) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if total > ZERO else Decimal("0.0")
        bar = "#" * bar_len
        lines.append(f"  {category:<{label_width}}  {bar:<{width}}  {currency}{amount:>9,.2f} ({pct:>5.1f}%)")
    return "\n".join(lines)


def format_summary_report(summary: MonthlySummary, currency: str = "$") -> str:
    """Format a full human-readable monthly report."""
    lines = [
        f"=== Personal Finance Summary: {summary.month} ===",
        f"Transactions : {summary.transaction_count}",
        f"Total Income : {currency}{summary.total_income:,.2f}",
        f"Total Expense: {currency}{summary.total_expense:,.2f}",
        f"Net Balance  : {currency}{summary.net:,.2f}",
        f"Savings Rate : {summary.savings_rate:.1f}%",
        "",
        "Expenses by Category:",
        format_ascii_bar_chart(summary.expense_by_category, currency=currency),
    ]
    if summary.budget_statuses:
        lines.extend(["", "Budget Status:"])
        for bs in summary.budget_statuses:
            lines.append(
                f"  [{bs.status:<8}] {bs.category:<14} "
                f"{currency}{bs.spent:,.2f} / {currency}{bs.limit:,.2f} "
                f"({bs.percent_used:.1f}% | rem {currency}{bs.remaining:,.2f})"
            )
    return "\n".join(lines)
