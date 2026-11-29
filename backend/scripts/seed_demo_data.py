"""
Seed 16+ fake customers and 20+ fake deals in Zoho CRM + Zoho Books,
run them through the Bridge integration, and simulate realistic finance states:
  - Fully invoiced & paid (COMPLETED)
  - Fully invoiced & partially paid
  - Partly invoiced (M1 only, M1+M2)
  - Partial payments
  - Overdue invoices across 1-30, 31-60, 61-90, and 90+ day buckets
  - Voided invoice
  - Ambiguous customer match (AWAITING_CUSTOMER_REVIEW)
  - Unmapped item (UNMAPPED_ITEMS)

Usage:
    cd backend
    .venv/Scripts/python.exe -m scripts.seed_demo_data
"""

from datetime import date, timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.clients.zoho_client import ZohoBooksClient
from app.clients.zoho_crm_client import ZohoCrmClient
from app.database import Base, SessionLocal, engine
from app.models import DealSync
from app.services.sync_crm_to_zoho import create_milestone_invoice, sync_deal_to_zoho
from app.services.sync_zoho_to_crm import sync_zoho_to_crm


def get_existing_crm_accounts(crm: ZohoCrmClient) -> dict[str, str]:
    try:
        res = crm.request("GET", "/Accounts", params={"per_page": 200})
        return {a["Account_Name"]: str(a["id"]) for a in res.get("data", []) if a.get("Account_Name")}
    except Exception:
        return {}


def get_existing_crm_deals(crm: ZohoCrmClient) -> dict[str, str]:
    try:
        res = crm.request("GET", "/Deals", params={"per_page": 200})
        return {d["Deal_Name"]: str(d["id"]) for d in res.get("data", []) if d.get("Deal_Name")}
    except Exception:
        return {}


def ensure_crm_account(
    crm: ZohoCrmClient,
    cache: dict[str, str],
    name: str,
    email: str,
    website: str,
) -> str:
    if name in cache:
        return cache[name]
    res = crm.request(
        "POST",
        "/Accounts",
        json_body={
            "data": [
                {
                    "Account_Name": name,
                    "Website": website,
                    "Description": f"Billing Email: {email}",
                }
            ]
        },
    )
    acc_id = str(res["data"][0]["details"]["id"])
    cache[name] = acc_id
    return acc_id


def ensure_crm_deal(
    crm: ZohoCrmClient,
    cache: dict[str, str],
    deal_name: str,
    account_id: str,
    amount: int,
    item_name: str = "Annual Support",
) -> str:
    if deal_name in cache:
        return cache[deal_name]
    res = crm.request(
        "POST",
        "/Deals",
        json_body={
            "data": [
                {
                    "Deal_Name": deal_name,
                    "Account_Name": {"id": account_id},
                    "Stage": "Closed Won",
                    "Amount": amount,
                    "Closing_Date": date.today().isoformat(),
                    "Description": f"{item_name} | 1 | {amount}",
                }
            ]
        },
    )
    deal_id = str(res["data"][0]["details"]["id"])
    cache[deal_name] = deal_id
    return deal_id


def ensure_zoho_customer(
    zoho: ZohoBooksClient,
    existing_by_name: dict[str, str],
    name: str,
    email: str,
    aed_currency_id: str | None,
) -> str:
    if name in existing_by_name:
        return existing_by_name[name]
    payload: dict = {
        "contact_name": name,
        "company_name": name,
        "contact_type": "customer",
        "email": email,
    }
    if aed_currency_id:
        payload["currency_id"] = aed_currency_id
    created = zoho.create_customer(payload)
    cid = str(created["contact_id"])
    existing_by_name[name] = cid
    return cid


def mark_sent(zoho: ZohoBooksClient, invoice_id: str) -> None:
    try:
        zoho.request("POST", f"/invoices/{invoice_id}/status/sent")
    except Exception as exc:
        print(f"  [warn] mark_sent {invoice_id}: {exc}")


def make_overdue(zoho: ZohoBooksClient, invoice_id: str, days_overdue: int) -> None:
    due = date.today() - timedelta(days=days_overdue)
    issued = due - timedelta(days=15)
    try:
        zoho.request(
            "PUT",
            f"/invoices/{invoice_id}",
            json_body={
                "date": issued.isoformat(),
                "due_date": due.isoformat(),
                "payment_terms": 0,
                "payment_terms_label": "Custom",
                "reason": "Seed historical overdue invoice",
            },
        )
    except Exception as exc:
        print(f"  [warn] make_overdue {invoice_id}: {exc}")


def record_payment(zoho: ZohoBooksClient, customer_id: str, invoice_id: str, amount: float) -> None:
    try:
        zoho.request(
            "POST",
            "/customerpayments",
            json_body={
                "customer_id": customer_id,
                "payment_mode": "banktransfer",
                "amount": round(amount, 2),
                "date": date.today().isoformat(),
                "invoices": [{"invoice_id": invoice_id, "amount_applied": round(amount, 2)}],
            },
        )
    except Exception as exc:
        print(f"  [warn] record_payment {invoice_id} ({amount}): {exc}")


def void_invoice(zoho: ZohoBooksClient, invoice_id: str) -> None:
    try:
        zoho.request("POST", f"/invoices/{invoice_id}/status/void")
    except Exception as exc:
        print(f"  [warn] void_invoice {invoice_id}: {exc}")


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        crm = ZohoCrmClient(db)
        zoho = ZohoBooksClient(db)

        aed_currency_id = None
        for cur in zoho.list_currencies():
            if str(cur.get("currency_code", "")).upper() == "AED":
                aed_currency_id = str(cur["currency_id"])
                break

        existing_zb_customers = {
            c.get("contact_name", ""): str(c["contact_id"]) for c in zoho.list_customers()
        }
        # Pre-seed 2 ambiguous candidates in Zoho Books for Falcon Logistics
        ensure_zoho_customer(
            zoho, existing_zb_customers, "Falcon Logistics LLC", "ap@falconllc.example", aed_currency_id
        )
        ensure_zoho_customer(
            zoho, existing_zb_customers, "Falcon Logistics FZ-LLC", "ap@falconfz.example", aed_currency_id
        )

        crm_accounts = get_existing_crm_accounts(crm)
        crm_deals = get_existing_crm_deals(crm)

        # (account_name, email, website, deal_name, amount, item_name, scenario)
        seed_plan = [
            ("Al Noor Trading FZE", "accounts@alnoortrading.example", "alnoortrading.example",
             "Al Noor ERP Phase 1", 80000, "Annual Support", "completed"),
            ("Al Noor Trading FZE", "accounts@alnoortrading.example", "alnoortrading.example",
             "Al Noor Branch Expansion", 40000, "Enterprise", "m1_only_sent"),
            ("Crescent Cloud Systems LLC", "billing@crescentcloud.example", "crescentcloud.example",
             "Crescent Annual Support", 60000, "Annual Support", "partial_pay_m1_m2_sent"),
            ("Dune Horizon Logistics LLC", "ap@dunehorizon.example", "dunehorizon.example",
             "Dune Fleet Automation", 100000, "Enterprise", "overdue_15_m2_sent"),
            ("Mirage Retail Group FZE", "finance@mirageretail.example", "mirageretail.example",
             "Mirage POS Integration", 50000, "Annual Support", "overdue_45"),
            ("Red Sea Energy Corp", "accounts@redseaenergy.example", "redseaenergy.example",
             "Red Sea Compliance Suite", 90000, "Enterprise", "overdue_72_partial"),
            ("Sands Capital Advisory LLC", "ops@sandscapital.example", "sandscapital.example",
             "Sands Core Platform", 150000, "Enterprise", "overdue_110_m2_paid"),
            ("Cedar FinTech Solutions", "pay@cedarfintech.example", "cedarfintech.example",
             "Cedar API Gateway", 70000, "Annual Support", "void_m1_sent_m2"),
            ("Pearl Maritime Services LLC", "finance@pearlmaritime.example", "pearlmaritime.example",
             "Pearl Port Billing", 110000, "Enterprise", "completed"),
            ("Pearl Maritime Services LLC", "finance@pearlmaritime.example", "pearlmaritime.example",
             "Pearl Customs Module", 30000, "Annual Support", "m1_m2_sent"),
            ("Vanguard Gulf Engineering", "ap@vanguardgulf.example", "vanguardgulf.example",
             "Vanguard CAD Sync", 85000, "Enterprise", "m1_paid_partly_invoiced"),
            ("Zaytoon Hospitality FZE", "billing@zaytoonhosp.example", "zaytoonhosp.example",
             "Zaytoon PMS Rollout", 64000, "Annual Support", "partial_pay_m1"),
            ("Breeze Renewable Tech LLC", "accounts@breezerenew.example", "breezerenew.example",
             "Breeze Grid Telemetry", 95000, "Enterprise", "overdue_12_m2_sent"),
            ("Oryx Healthcare Partners", "finance@oryxhealth.example", "oryxhealth.example",
             "Oryx Patient Portal", 120000, "Enterprise", "m1_paid_m2_sent"),
            ("Oryx Healthcare Partners", "finance@oryxhealth.example", "oryxhealth.example",
             "Oryx Lab Billing", 45000, "Annual Support", "overdue_38"),
            ("Gulfline Telecom FZE", "ap@gulflinetel.example", "gulflinetel.example",
             "Gulfline NOC Upgrade", 200000, "Enterprise", "m1_m2_paid_m3_sent"),
            ("Kestrel Aviation Services", "billing@kestrelair.example", "kestrelair.example",
             "Kestrel Hangar Suite", 75000, "Annual Support", "m1_draft"),
            ("Meridian Freight Group LLC", "accounts@meridianfreight.example", "meridianfreight.example",
             "Meridian Customs EDI", 55000, "Annual Support", "overdue_95"),
            ("Solstice Media Holdings", "finance@solsticemedia.example", "solsticemedia.example",
             "Solstice Ad Billing", 48000, "Legacy Ad Connector", "unmapped"),
            ("Falcon Logistics", "ops@falcongroup.example", "falcongroup.example",
             "Falcon Warehouse Bridge", 65000, "Annual Support", "ambiguous_customer"),
        ]

        print(f"Seeding {len(seed_plan)} deals across fake accounts...")
        for idx, (acc_name, email, website, deal_name, amount, item_name, scenario) in enumerate(seed_plan, 1):
            print(f"\n[{idx}/{len(seed_plan)}] {deal_name} ({acc_name}) -> {scenario}")
            acc_id = ensure_crm_account(crm, crm_accounts, acc_name, email, website)
            deal_id = ensure_crm_deal(crm, crm_deals, deal_name, acc_id, amount, item_name)

            existing_ds = db.query(DealSync).filter_by(crm_deal_id=deal_id).first()
            already_done = existing_ds is not None and existing_ds.sync_status in (
                "SALES_ORDER_CREATED",
                "COMPLETED",
                "AWAITING_CUSTOMER_REVIEW",
                "UNMAPPED_ITEMS",
            )
            if not already_done:
                ds = sync_deal_to_zoho(db, deal_id, raise_milestone=1)
            else:
                ds = existing_ds

            print(f"  Sync status: {ds.sync_status} | SO: {ds.zoho_sales_order_number}")
            if ds.sync_status in ("AWAITING_CUSTOMER_REVIEW", "UNMAPPED_ITEMS", "FAILED_PERMANENT"):
                continue

            if already_done and any(m.status in ("paid", "void", "overdue", "partially_paid") for m in ds.milestones):
                print("  Already has finance activity; skipping invoice mutations.")
                continue

            # Ensure needed milestones exist
            if scenario in ("completed", "m1_m2_paid_m3_sent"):
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                m3 = create_milestone_invoice(db, zoho, ds, 3)
                for m in (m1, m2, m3):
                    mark_sent(zoho, m.zoho_invoice_id)
                record_payment(zoho, ds.zoho_customer_id, m1.zoho_invoice_id, float(m1.total_amount))
                record_payment(zoho, ds.zoho_customer_id, m2.zoho_invoice_id, float(m2.total_amount))
                if scenario == "completed":
                    record_payment(zoho, ds.zoho_customer_id, m3.zoho_invoice_id, float(m3.total_amount))

            elif scenario == "m1_only_sent":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)

            elif scenario == "partial_pay_m1_m2_sent":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                mark_sent(zoho, m2.zoho_invoice_id)
                record_payment(zoho, ds.zoho_customer_id, m1.zoho_invoice_id, round(float(m1.total_amount) * 0.4, 2))

            elif scenario == "overdue_15_m2_sent":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 15)
                mark_sent(zoho, m2.zoho_invoice_id)

            elif scenario == "overdue_45":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 45)

            elif scenario == "overdue_72_partial":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 72)
                record_payment(zoho, ds.zoho_customer_id, m1.zoho_invoice_id, 15000.0)

            elif scenario == "overdue_110_m2_paid":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 110)
                mark_sent(zoho, m2.zoho_invoice_id)
                record_payment(zoho, ds.zoho_customer_id, m2.zoho_invoice_id, float(m2.total_amount))

            elif scenario == "void_m1_sent_m2":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                void_invoice(zoho, m1.zoho_invoice_id)
                mark_sent(zoho, m2.zoho_invoice_id)

            elif scenario == "m1_m2_sent":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                mark_sent(zoho, m2.zoho_invoice_id)

            elif scenario == "m1_paid_partly_invoiced":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)
                record_payment(zoho, ds.zoho_customer_id, m1.zoho_invoice_id, float(m1.total_amount))

            elif scenario == "partial_pay_m1":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)
                record_payment(zoho, ds.zoho_customer_id, m1.zoho_invoice_id, 15000.0)

            elif scenario == "overdue_12_m2_sent":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 12)
                mark_sent(zoho, m2.zoho_invoice_id)

            elif scenario == "m1_paid_m2_sent":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                m2 = create_milestone_invoice(db, zoho, ds, 2)
                mark_sent(zoho, m1.zoho_invoice_id)
                record_payment(zoho, ds.zoho_customer_id, m1.zoho_invoice_id, float(m1.total_amount))
                mark_sent(zoho, m2.zoho_invoice_id)

            elif scenario == "overdue_38":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 38)

            elif scenario == "overdue_95":
                m1 = create_milestone_invoice(db, zoho, ds, 1)
                mark_sent(zoho, m1.zoho_invoice_id)
                make_overdue(zoho, m1.zoho_invoice_id, 95)

            elif scenario == "m1_draft":
                pass  # leave M1 in draft

        print("\nRunning final Zoho Books -> Zoho CRM rollup sync...")
        summary = sync_zoho_to_crm(db)
        print("Final sync summary:", summary)
    finally:
        db.close()


if __name__ == "__main__":
    main()
