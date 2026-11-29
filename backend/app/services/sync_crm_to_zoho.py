import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models import CustomerMatchReview, DealSync, ItemMapping, MilestoneInvoice
from app.services.audit_log import PermanentApiError, TransientApiError
from app.clients.zoho_crm_client import ZohoCrmClient
from app.domain.matching import (
    CrmCompany,
    CrmLineItem,
    MatchStatus,
    ZohoCustomerCandidate,
    ZohoItem,
    map_deal_items,
    match_customer,
)
from app.domain.money import calculate_vat_and_total, round_money, split_into_milestones
from app.clients.zoho_client import ZohoBooksClient


def _find_vat_tax_id(zoho: ZohoBooksClient, vat_rate: Decimal, crm_deal_id: str) -> Optional[str]:
    taxes = zoho.list_taxes(crm_deal_id=crm_deal_id)
    for tax in taxes:
        pct = Decimal(str(tax.get("tax_percentage", 0)))
        if pct == vat_rate:
            return str(tax["tax_id"])
    return None


def _ensure_milestones_in_db(db: Session, deal_sync: DealSync) -> list[MilestoneInvoice]:
    existing = {
        m.milestone_number: m
        for m in db.query(MilestoneInvoice).filter_by(deal_sync_id=deal_sync.id).all()
    }
    if len(existing) == 3:
        return [existing[1], existing[2], existing[3]]

    breakdowns = split_into_milestones(deal_sync.net_amount, deal_sync.vat_rate)
    rows: list[MilestoneInvoice] = []
    for b in breakdowns:
        if b.milestone_number in existing:
            rows.append(existing[b.milestone_number])
            continue
        row = MilestoneInvoice(
            deal_sync_id=deal_sync.id,
            milestone_number=b.milestone_number,
            label=b.label,
            percentage=b.percentage,
            net_amount=b.net_amount,
            vat_amount=b.vat_amount,
            total_amount=b.total_amount,
            status="not_created",
        )
        db.add(row)
        rows.append(row)
    db.commit()
    return rows


def sync_deal_to_zoho(
    db: Session,
    crm_deal_id: str,
    *,
    raise_milestone: Optional[int] = 1,
) -> DealSync:
    """
    Idempotently sync a Zoho CRM Closed Won deal to Zoho Books:
      1. Fetch deal, account, and line items (or Description lines) from Zoho CRM
      2. Match or create Zoho customer (pause for human if ambiguous)
      3. Strictly map CRM products to Zoho items (never guess)
      4. Create Sales Order (with crash-recovery reference lookup)
      5. Optionally raise milestone invoice (1, 2, or 3)
    """
    sync_run_id = uuid.uuid4().hex[:12]
    crm = ZohoCrmClient(db, sync_run_id=sync_run_id)
    zoho = ZohoBooksClient(db, sync_run_id=sync_run_id)

    deal_sync = db.query(DealSync).filter_by(crm_deal_id=crm_deal_id).first()

    try:
        z_deal = crm.get_deal(crm_deal_id)
        deal_name = z_deal.get("Deal_Name") or f"Deal {crm_deal_id}"
        deal_stage = (z_deal.get("Stage") or "").strip().lower()
        currency = z_deal.get("Currency") or "AED"
        net_amount = round_money(z_deal.get("Amount") or "0")

        # Out-of-order / non-Closed-Won guard
        if deal_stage != "closed won":
            if deal_sync is None:
                deal_sync = DealSync(
                    crm_deal_id=crm_deal_id,
                    deal_name=deal_name,
                    deal_stage=deal_stage,
                    crm_company_name="Unknown",
                    net_amount=net_amount,
                    currency=currency,
                    sync_status="IGNORED_NOT_WON",
                )
                db.add(deal_sync)
                db.commit()
            return deal_sync

        # Load associated account (company)
        account_ref = z_deal.get("Account_Name") or {}
        company_id = str(account_ref.get("id") or "")
        if not company_id:
            raise PermanentApiError(f"Deal {crm_deal_id} has no associated Account in Zoho CRM")

        z_account = crm.get_account(company_id, crm_deal_id=crm_deal_id)
        crm_company = CrmCompany(
            name=z_account.get("Account_Name") or account_ref.get("name") or f"Account {company_id}",
            email=z_account.get("Email"),
            domain=z_account.get("Website"),
            tax_number=z_account.get("TRN") or z_account.get("Tax_Number"),
        )

        # Load deal products (native /Products if available, else parse Description lines: Name | Qty | Price)
        raw_products = crm.get_deal_products(crm_deal_id)
        crm_items: list[CrmLineItem] = []
        for prod in raw_products:
            crm_items.append(
                CrmLineItem(
                    product_id=str(prod.get("id") or ""),
                    sku=prod.get("Product_Code"),
                    name=prod.get("Product_Name") or "Unnamed Item",
                    quantity=int(float(prod.get("quantity") or prod.get("Quantity") or 1)),
                    unit_price=str(prod.get("unit_price") or prod.get("Unit_Price") or prod.get("list_price") or "0"),
                )
            )

        if not crm_items and z_deal.get("Description"):
            for idx, line in enumerate(str(z_deal["Description"]).splitlines(), start=1):
                parts = [p.strip() for p in line.split("|")]
                if len(parts) == 3 and parts[0]:
                    crm_items.append(
                        CrmLineItem(
                            product_id=f"desc-{crm_deal_id}-{idx}",
                            sku=None,
                            name=parts[0],
                            quantity=int(float(parts[1])),
                            unit_price=parts[2],
                        )
                    )

        if deal_sync is None:
            deal_sync = DealSync(
                crm_deal_id=crm_deal_id,
                deal_name=deal_name,
                deal_stage=deal_stage,
                crm_company_id=company_id,
                crm_company_name=crm_company.name,
                crm_company_email=crm_company.email,
                crm_company_tax_number=crm_company.tax_number,
                net_amount=net_amount,
                vat_rate=Decimal("5.00"),
                currency=currency,
                sync_status="PENDING",
            )
            db.add(deal_sync)
            db.commit()
            db.refresh(deal_sync)

        _ensure_milestones_in_db(db, deal_sync)

        if not crm_items:
            raise PermanentApiError(
                f"Deal {crm_deal_id} has no products (add lines 'Item Name | Qty | Price' in Description)"
            )

        # Step B: Resolve Zoho Customer
        if not deal_sync.zoho_customer_id:
            raw_customers = zoho.list_customers(crm_deal_id=crm_deal_id)
            candidates = [
                ZohoCustomerCandidate(
                    contact_id=str(c["contact_id"]),
                    contact_name=c.get("contact_name", ""),
                    email=c.get("email"),
                    website=c.get("website"),
                    tax_number=c.get("tax_reg_no") or c.get("trn"),
                )
                for c in raw_customers
            ]
            match_res = match_customer(crm_company, candidates)

            if match_res.status == MatchStatus.AMBIGUOUS:
                existing_review = (
                    db.query(CustomerMatchReview)
                    .filter_by(deal_sync_id=deal_sync.id, status="OPEN")
                    .first()
                )
                if not existing_review:
                    review = CustomerMatchReview(
                        deal_sync_id=deal_sync.id,
                        crm_company_name=crm_company.name,
                        candidates_json=json.dumps([c.__dict__ for c in match_res.candidates]),
                        status="OPEN",
                    )
                    db.add(review)
                deal_sync.sync_status = "AWAITING_CUSTOMER_REVIEW"
                deal_sync.last_error = match_res.reason
                db.commit()
                return deal_sync

            if match_res.status == MatchStatus.MATCHED and match_res.matched_customer:
                deal_sync.zoho_customer_id = match_res.matched_customer.contact_id
                deal_sync.zoho_customer_name = match_res.matched_customer.contact_name
            else:
                currency_id = None
                for cur in zoho.list_currencies(crm_deal_id=crm_deal_id):
                    if str(cur.get("currency_code", "")).upper() == deal_sync.currency.upper():
                        currency_id = str(cur["currency_id"])
                        break

                customer_payload = {
                    "contact_name": crm_company.name,
                    "company_name": crm_company.name,
                    "contact_type": "customer",
                    "email": crm_company.email,
                }
                if currency_id:
                    customer_payload["currency_id"] = currency_id

                created = zoho.create_customer(customer_payload, crm_deal_id=crm_deal_id)
                deal_sync.zoho_customer_id = str(created["contact_id"])
                deal_sync.zoho_customer_name = created.get("contact_name", crm_company.name)

            db.commit()

        # Step C: Strict Item Mapping
        raw_zoho_items = zoho.list_items(crm_deal_id=crm_deal_id)
        zoho_items = [
            ZohoItem(item_id=str(i["item_id"]), sku=i.get("sku"), name=i.get("name", ""))
            for i in raw_zoho_items
        ]
        explicit_rows = db.query(ItemMapping).all()
        explicit_map = {r.crm_product_id: r.zoho_item_id for r in explicit_rows}

        mapping_res = map_deal_items(crm_items, zoho_items, explicit_mappings=explicit_map)
        if mapping_res.unmapped or mapping_res.ambiguous:
            missing_names = [i.name for i in mapping_res.unmapped] + [i.name for i, _ in mapping_res.ambiguous]
            deal_sync.sync_status = "UNMAPPED_ITEMS"
            deal_sync.last_error = f"Unmapped or ambiguous items (never guessed): {', '.join(missing_names)}"
            db.commit()
            return deal_sync

        # Step D: Create Sales Order (crash-safe)
        so_ref = f"CRM-{crm_deal_id}"
        tax_id = _find_vat_tax_id(zoho, deal_sync.vat_rate, crm_deal_id)

        if not deal_sync.zoho_sales_order_id:
            existing_so = zoho.find_sales_order_by_reference(so_ref, crm_deal_id=crm_deal_id)
            if existing_so:
                so = existing_so
            else:
                so_line_items = []
                for li in crm_items:
                    z_item = mapping_res.mapped[li.product_id]
                    entry = {
                        "item_id": z_item.item_id,
                        "quantity": li.quantity,
                        "rate": float(round_money(li.unit_price)),
                    }
                    if tax_id:
                        entry["tax_id"] = tax_id
                    so_line_items.append(entry)

                so = zoho.create_sales_order(
                    {
                        "customer_id": deal_sync.zoho_customer_id,
                        "reference_number": so_ref,
                        "line_items": so_line_items,
                        "notes": f"Synced from Zoho CRM Deal {crm_deal_id} ({deal_name})",
                    },
                    crm_deal_id=crm_deal_id,
                )

            _, _, expected_gross = calculate_vat_and_total(deal_sync.net_amount, deal_sync.vat_rate)
            deal_sync.zoho_sales_order_id = str(so["salesorder_id"])
            deal_sync.zoho_sales_order_number = so.get("salesorder_number")
            deal_sync.sales_order_total = round_money(so.get("total", expected_gross))
            deal_sync.sync_status = "SALES_ORDER_CREATED"
            deal_sync.last_error = None
            db.commit()

        # Step E: Raise Milestone Invoice if requested
        if raise_milestone in (1, 2, 3):
            create_milestone_invoice(db, zoho, deal_sync, raise_milestone, tax_id=tax_id)

        return deal_sync

    except TransientApiError as exc:
        if deal_sync:
            deal_sync.sync_status = "FAILED_TRANSIENT"
            deal_sync.last_error = str(exc)
            deal_sync.retry_count += 1
            delay_min = min(60, 2 ** deal_sync.retry_count)
            deal_sync.next_retry_at = datetime.now(timezone.utc) + timedelta(minutes=delay_min)
            db.commit()
        raise

    except PermanentApiError as exc:
        if deal_sync:
            deal_sync.sync_status = "FAILED_PERMANENT"
            deal_sync.last_error = str(exc)
            db.commit()
            try:
                crm.update_deal_properties(
                    crm_deal_id,
                    {"Next_Step": f"SYNC ERR: {str(exc)[:88]}"},
                )
            except Exception:
                pass
        raise


def create_milestone_invoice(
    db: Session,
    zoho: ZohoBooksClient,
    deal_sync: DealSync,
    milestone_number: int,
    *,
    tax_id: Optional[str] = None,
) -> MilestoneInvoice:
    milestone = (
        db.query(MilestoneInvoice)
        .filter_by(deal_sync_id=deal_sync.id, milestone_number=milestone_number)
        .first()
    )
    if not milestone:
        raise PermanentApiError(f"Milestone {milestone_number} not initialized for deal {deal_sync.crm_deal_id}")

    if milestone.zoho_invoice_id:
        return milestone

    if not deal_sync.zoho_sales_order_id:
        raise PermanentApiError(f"Cannot invoice milestone {milestone_number} before Sales Order exists")

    inv_ref = f"CRM-{deal_sync.crm_deal_id}-M{milestone_number}"
    existing_inv = zoho.find_invoice_by_reference(inv_ref, crm_deal_id=deal_sync.crm_deal_id)

    if existing_inv:
        inv = existing_inv
    else:
        if not tax_id:
            tax_id = _find_vat_tax_id(zoho, deal_sync.vat_rate, deal_sync.crm_deal_id)

        so_detail = zoho.get_sales_order(deal_sync.zoho_sales_order_id, crm_deal_id=deal_sync.crm_deal_id)
        so_items = so_detail.get("line_items", [])
        first_item_id = so_items[0].get("item_id") if so_items else None

        line_item = {
            "name": f"{deal_sync.deal_name} - Milestone {milestone_number} ({milestone.label})",
            "quantity": 1,
            "rate": float(milestone.net_amount),
        }
        if first_item_id:
            line_item["item_id"] = first_item_id
        if tax_id:
            line_item["tax_id"] = tax_id

        inv = zoho.create_invoice(
            {
                "customer_id": deal_sync.zoho_customer_id,
                "salesorder_id": deal_sync.zoho_sales_order_id,
                "reference_number": inv_ref,
                "payment_terms": 30,
                "line_items": [line_item],
                "notes": f"Milestone {milestone_number} ({milestone.label}) for CRM Deal {deal_sync.crm_deal_id}",
            },
            crm_deal_id=deal_sync.crm_deal_id,
        )

    milestone.zoho_invoice_id = str(inv["invoice_id"])
    milestone.invoice_number = inv.get("invoice_number")
    milestone.status = inv.get("status", "draft")
    milestone.balance = round_money(inv.get("balance", milestone.total_amount))
    if inv.get("due_date"):
        milestone.due_date = datetime.strptime(inv["due_date"], "%Y-%m-%d").date()
    milestone.last_synced_at = datetime.now(timezone.utc)
    db.commit()
    return milestone