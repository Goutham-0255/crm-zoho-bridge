from datetime import date
from decimal import Decimal

from app.services.money import (
    InvoiceRecord,
    calculate_vat_and_total,
    classify_aging_bucket,
    compute_customer_aging,
    compute_deal_financial_summary,
    split_into_milestones,
)


def test_example_deal_aed_120k_plus_5pct_vat():
    net, vat, gross = calculate_vat_and_total(Decimal("120000.00"), Decimal("5"))
    assert net == Decimal("120000.00")
    assert vat == Decimal("6000.00")
    assert gross == Decimal("126000.00")


def test_example_deal_milestones_50_30_20():
    milestones = split_into_milestones(Decimal("120000.00"), Decimal("5"))
    assert len(milestones) == 3

    assert milestones[0].net_amount == Decimal("60000.00")
    assert milestones[0].vat_amount == Decimal("3000.00")
    assert milestones[0].total_amount == Decimal("63000.00")

    assert milestones[1].net_amount == Decimal("36000.00")
    assert milestones[1].vat_amount == Decimal("1800.00")
    assert milestones[1].total_amount == Decimal("37800.00")

    assert milestones[2].net_amount == Decimal("24000.00")
    assert milestones[2].vat_amount == Decimal("1200.00")
    assert milestones[2].total_amount == Decimal("25200.00")

    assert sum(m.total_amount for m in milestones) == Decimal("126000.00")


def test_odd_amount_milestones_sum_exactly_to_sales_order_total():
    milestones = split_into_milestones(Decimal("100.03"), Decimal("5"))
    _, _, gross = calculate_vat_and_total(Decimal("100.03"), Decimal("5"))
    assert sum(m.net_amount for m in milestones) == Decimal("100.03")
    assert sum(m.total_amount for m in milestones) == gross


def test_deal_financial_summary_excludes_voided_and_computes_partial_payments():
    invoices = [
        InvoiceRecord("inv1", "INV-001", Decimal("63000.00"), Decimal("0.00"), date(2026, 10, 1), "paid", "deal-1"),
        InvoiceRecord("inv2", "INV-002", Decimal("37800.00"), Decimal("17800.00"), date(2026, 11, 15), "partially_paid", "deal-1"),
        InvoiceRecord("inv3", "INV-003", Decimal("37800.00"), Decimal("37800.00"), date(2026, 11, 1), "void", "deal-1"),
    ]
    summary = compute_deal_financial_summary(
        sales_order_total=Decimal("126000.00"),
        invoices=invoices,
        as_of_date=date(2026, 11, 29),
    )

    assert summary.invoiced_total == Decimal("100800.00")
    assert summary.collected_total == Decimal("83000.00")
    assert summary.percentage_invoiced == Decimal("80.00")
    assert summary.percentage_collected == Decimal("65.87")
    assert summary.amount_invoiced_unpaid == Decimal("17800.00")
    assert summary.amount_not_yet_invoiced == Decimal("25200.00")
    assert summary.next_due_date == date(2026, 11, 15)
    assert summary.is_overdue is True


def test_aging_buckets_and_oldest_unpaid_invoice():
    as_of = date(2026, 11, 29)
    assert classify_aging_bucket(date(2026, 12, 5), as_of) == "current"
    assert classify_aging_bucket(date(2026, 11, 29), as_of) == "current"
    assert classify_aging_bucket(date(2026, 11, 10), as_of) == "1-30"
    assert classify_aging_bucket(date(2026, 10, 15), as_of) == "31-60"
    assert classify_aging_bucket(date(2026, 9, 10), as_of) == "61-90"
    assert classify_aging_bucket(date(2026, 8, 1), as_of) == "90+"

    invoices = [
        InvoiceRecord("i1", "INV-10", Decimal("1000.00"), Decimal("1000.00"), date(2026, 12, 5), "sent", "d1"),
        InvoiceRecord("i2", "INV-11", Decimal("2000.00"), Decimal("500.00"), date(2026, 11, 10), "overdue", "d2"),
        InvoiceRecord("i3", "INV-12", Decimal("3000.00"), Decimal("3000.00"), date(2026, 8, 1), "overdue", "d3"),
        InvoiceRecord("i4", "INV-13", Decimal("4000.00"), Decimal("0.00"), date(2026, 7, 1), "paid", "d4"),
    ]
    aging = compute_customer_aging("cust-1", "Desert Tech LLC", invoices, as_of_date=as_of)

    assert aging.outstanding_total == Decimal("4500.00")
    assert aging.current == Decimal("1000.00")
    assert aging.bucket_1_30 == Decimal("500.00")
    assert aging.bucket_90_plus == Decimal("3000.00")
    assert aging.oldest_unpaid_invoice_number == "INV-12"
    assert aging.oldest_unpaid_due_date == date(2026, 8, 1)
    assert aging.oldest_unpaid_deal_ids == ["d3"]