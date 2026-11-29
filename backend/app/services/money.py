from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional


TWO_DP = Decimal("0.01")
ZERO = Decimal("0.00")
HUNDRED = Decimal("100.00")


def round_money(value: Decimal | int | float | str) -> Decimal:
    """Round any numeric value to 2 decimal places using financial half-up rounding."""
    return Decimal(str(value)).quantize(TWO_DP, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class MilestoneBreakdown:
    milestone_number: int
    label: str
    percentage: Decimal
    net_amount: Decimal
    vat_amount: Decimal
    total_amount: Decimal


def calculate_vat_and_total(
    net_amount: Decimal | str | int,
    vat_rate_percent: Decimal | str | int = Decimal("5"),
) -> tuple[Decimal, Decimal, Decimal]:
    """Return (net_amount, vat_amount, gross_total) rounded to 2 decimal places."""
    net = round_money(net_amount)
    rate = Decimal(str(vat_rate_percent)) / HUNDRED
    vat = round_money(net * rate)
    gross = round_money(net + vat)
    return net, vat, gross


def split_into_milestones(
    net_total: Decimal | str | int,
    vat_rate_percent: Decimal | str | int = Decimal("5"),
) -> list[MilestoneBreakdown]:
    """
    Split a deal into 3 milestones:
      1) 50% on signing
      2) 30% at go-live
      3) 20% ninety days after go-live

    Milestone 3 absorbs any 0.01 rounding remainder so the three
    milestones sum *exactly* to net_total, vat_total, and gross_total.
    """
    net, vat, gross = calculate_vat_and_total(net_total, vat_rate_percent)

    m1_net = round_money(net * Decimal("0.50"))
    m2_net = round_money(net * Decimal("0.30"))
    m3_net = round_money(net - m1_net - m2_net)

    m1_vat = round_money(vat * Decimal("0.50"))
    m2_vat = round_money(vat * Decimal("0.30"))
    m3_vat = round_money(vat - m1_vat - m2_vat)

    m1_total = round_money(m1_net + m1_vat)
    m2_total = round_money(m2_net + m2_vat)
    m3_total = round_money(gross - m1_total - m2_total)

    if m3_net + m3_vat != m3_total:
        m3_vat = round_money(m3_total - m3_net)

    return [
        MilestoneBreakdown(1, "50% on signing", Decimal("50"), m1_net, m1_vat, m1_total),
        MilestoneBreakdown(2, "30% at go-live", Decimal("30"), m2_net, m2_vat, m2_total),
        MilestoneBreakdown(3, "20% 90 days after go-live", Decimal("20"), m3_net, m3_vat, m3_total),
    ]


@dataclass(frozen=True)
class InvoiceRecord:
    invoice_id: str
    invoice_number: str
    total: Decimal
    balance: Decimal
    due_date: Optional[date]
    status: str  # draft, sent, overdue, paid, partially_paid, void, deleted
    crm_deal_id: Optional[str] = None


@dataclass(frozen=True)
class DealFinancialSummary:
    sales_order_total: Decimal
    invoiced_total: Decimal
    collected_total: Decimal
    percentage_invoiced: Decimal
    percentage_collected: Decimal
    amount_invoiced_unpaid: Decimal
    amount_not_yet_invoiced: Decimal
    next_due_date: Optional[date]
    is_overdue: bool


ACTIVE_INVOICE_EXCLUDED_STATUSES = {"void", "voided", "deleted"}


def compute_deal_financial_summary(
    sales_order_total: Decimal | str | int,
    invoices: Iterable[InvoiceRecord],
    as_of_date: Optional[date] = None,
) -> DealFinancialSummary:
    """Compute CRM rollup fields from Zoho Books invoices (excluding void/deleted)."""
    today = as_of_date or date.today()
    so_total = round_money(sales_order_total)

    active = [
        inv for inv in invoices
        if inv.status.lower().strip() not in ACTIVE_INVOICE_EXCLUDED_STATUSES
    ]

    invoiced_total = round_money(sum((round_money(inv.total) for inv in active), ZERO))
    unpaid_total = round_money(sum((round_money(inv.balance) for inv in active), ZERO))
    collected_total = round_money(invoiced_total - unpaid_total)
    not_yet_invoiced = round_money(max(ZERO, so_total - invoiced_total))

    if so_total > ZERO:
        pct_invoiced = round_money((invoiced_total / so_total) * HUNDRED)
        pct_collected = round_money((collected_total / so_total) * HUNDRED)
    else:
        pct_invoiced = ZERO
        pct_collected = ZERO

    unpaid_with_due = [
        inv for inv in active
        if round_money(inv.balance) > ZERO and inv.due_date is not None
    ]
    next_due_date = min((inv.due_date for inv in unpaid_with_due), default=None)
    is_overdue = any(inv.due_date < today for inv in unpaid_with_due if inv.due_date is not None)

    return DealFinancialSummary(
        sales_order_total=so_total,
        invoiced_total=invoiced_total,
        collected_total=collected_total,
        percentage_invoiced=pct_invoiced,
        percentage_collected=pct_collected,
        amount_invoiced_unpaid=unpaid_total,
        amount_not_yet_invoiced=not_yet_invoiced,
        next_due_date=next_due_date,
        is_overdue=is_overdue,
    )


@dataclass(frozen=True)
class CustomerAgingSummary:
    customer_id: str
    customer_name: str
    outstanding_total: Decimal
    current: Decimal
    bucket_1_30: Decimal
    bucket_31_60: Decimal
    bucket_61_90: Decimal
    bucket_90_plus: Decimal
    oldest_unpaid_invoice_number: Optional[str]
    oldest_unpaid_due_date: Optional[date]
    oldest_unpaid_deal_ids: list[str]


def classify_aging_bucket(due_date: Optional[date], as_of_date: date) -> str:
    """Return aging bucket key for an unpaid invoice."""
    if due_date is None or due_date >= as_of_date:
        return "current"
    days_past_due = (as_of_date - due_date).days
    if days_past_due <= 30:
        return "1-30"
    if days_past_due <= 60:
        return "31-60"
    if days_past_due <= 90:
        return "61-90"
    return "90+"


def compute_customer_aging(
    customer_id: str,
    customer_name: str,
    invoices: Iterable[InvoiceRecord],
    as_of_date: Optional[date] = None,
) -> CustomerAgingSummary:
    """Compute aging buckets and oldest unpaid invoice for one customer."""
    today = as_of_date or date.today()
    buckets = {
        "current": ZERO,
        "1-30": ZERO,
        "31-60": ZERO,
        "61-90": ZERO,
        "90+": ZERO,
    }

    unpaid = [
        inv for inv in invoices
        if inv.status.lower().strip() not in ACTIVE_INVOICE_EXCLUDED_STATUSES
        and round_money(inv.balance) > ZERO
    ]

    for inv in unpaid:
        bucket = classify_aging_bucket(inv.due_date, today)
        buckets[bucket] = round_money(buckets[bucket] + round_money(inv.balance))

    outstanding_total = round_money(sum(buckets.values(), ZERO))

    oldest_inv: Optional[InvoiceRecord] = None
    with_due = [inv for inv in unpaid if inv.due_date is not None]
    if with_due:
        oldest_inv = min(with_due, key=lambda i: (i.due_date, i.invoice_number))
    elif unpaid:
        oldest_inv = unpaid[0]

    deal_ids: list[str] = []
    if oldest_inv and oldest_inv.crm_deal_id:
        deal_ids = [oldest_inv.crm_deal_id]

    return CustomerAgingSummary(
        customer_id=customer_id,
        customer_name=customer_name,
        outstanding_total=outstanding_total,
        current=buckets["current"],
        bucket_1_30=buckets["1-30"],
        bucket_31_60=buckets["31-60"],
        bucket_61_90=buckets["61-90"],
        bucket_90_plus=buckets["90+"],
        oldest_unpaid_invoice_number=oldest_inv.invoice_number if oldest_inv else None,
        oldest_unpaid_due_date=oldest_inv.due_date if oldest_inv else None,
        oldest_unpaid_deal_ids=deal_ids,
    )