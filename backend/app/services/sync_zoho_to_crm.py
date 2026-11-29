import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models import DealSync, MilestoneInvoice
from app.clients.zoho_crm_client import ZohoCrmClient
from app.domain.money import InvoiceRecord, compute_deal_financial_summary, round_money
from app.clients.zoho_client import ZohoBooksClient
from app.services.audit_log import PermanentApiError


def _parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _sync_single_deal_to_crm(db: Session, crm: ZohoCrmClient, deal_sync: DealSync) -> bool:
    """Compute rollups for one deal and PUT Zoho CRM only if values changed."""
    milestones = db.query(MilestoneInvoice).filter_by(deal_sync_id=deal_sync.id).all()
    invoice_records = [
        InvoiceRecord(
            invoice_id=m.zoho_invoice_id or f"pending-{m.milestone_number}",
            invoice_number=m.invoice_number or f"M{m.milestone_number}",
            total=m.total_amount,
            balance=m.balance if m.balance is not None else m.total_amount,
            due_date=m.due_date,
            status=m.status,
            crm_deal_id=deal_sync.crm_deal_id,
        )
        for m in milestones
        if m.zoho_invoice_id is not None
    ]

    so_total = deal_sync.sales_order_total or Decimal("0.00")
    summary = compute_deal_financial_summary(so_total, invoice_records)

    if (
        deal_sync.zoho_sales_order_id
        and summary.sales_order_total > Decimal("0.00")
        and summary.percentage_invoiced >= Decimal("100.00")
        and summary.percentage_collected >= Decimal("100.00")
        and summary.amount_invoiced_unpaid == Decimal("0.00")
    ):
        deal_sync.sync_status = "COMPLETED"
    elif deal_sync.sync_status == "COMPLETED":
        deal_sync.sync_status = "SALES_ORDER_CREATED"

    next_step_text = (
        f"SO:{deal_sync.zoho_sales_order_number or '-'}|"
        f"Tot:{summary.sales_order_total}|"
        f"Inv:{summary.percentage_invoiced}%|"
        f"Pd:{summary.percentage_collected}%|"
        f"Due:{summary.next_due_date.isoformat() if summary.next_due_date else '-'}|"
        f"OD:{'Y' if summary.is_overdue else 'N'}"
    )[:100]

    crm_payload = {"Next_Step": next_step_text}

    payload_hash = hashlib.sha256(json.dumps(crm_payload, sort_keys=True).encode("utf-8")).hexdigest()
    if payload_hash == deal_sync.last_crm_payload_hash:
        return False  # Nothing changed — skip CRM write

    try:
        crm.update_deal_properties(deal_sync.crm_deal_id, crm_payload)
    except PermanentApiError:
        # Don't repeat identical invalid-ID CRM writes on every future sync.
        deal_sync.last_crm_payload_hash = payload_hash
        db.commit()
        raise
    deal_sync.last_crm_payload_hash = payload_hash
    db.commit()
    return True


def sync_zoho_to_crm(db: Session, modified_since_iso: Optional[str] = None) -> dict[str, int]:
    """
    Pull updated invoices from Zoho Books, update local snapshots,
    and push changed rollups back to Zoho CRM.
    """
    sync_run_id = uuid.uuid4().hex[:12]
    zoho = ZohoBooksClient(db, sync_run_id=sync_run_id)
    crm = ZohoCrmClient(db, sync_run_id=sync_run_id)

    zoho_invoices = zoho.list_invoices(last_modified_time=modified_since_iso)
    affected_deal_ids: set[int] = set()

    for z_inv in zoho_invoices:
        inv_id = str(z_inv["invoice_id"])
        ref = z_inv.get("reference_number") or ""

        milestone = db.query(MilestoneInvoice).filter_by(zoho_invoice_id=inv_id).first()
        if not milestone and ref.startswith("CRM-"):
            # Match e.g. CRM-12345-M1
            parts = ref.rsplit("-M", 1)
            if len(parts) == 2 and parts[1].isdigit():
                crm_deal_id = parts[0].replace("CRM-", "", 1)
                ds = db.query(DealSync).filter_by(crm_deal_id=crm_deal_id).first()
                if ds:
                    milestone = (
                        db.query(MilestoneInvoice)
                        .filter_by(deal_sync_id=ds.id, milestone_number=int(parts[1]))
                        .first()
                    )

        if not milestone:
            continue

        milestone.zoho_invoice_id = inv_id
        milestone.invoice_number = z_inv.get("invoice_number") or milestone.invoice_number
        milestone.status = (z_inv.get("status") or milestone.status).lower()
        milestone.balance = round_money(z_inv.get("balance", milestone.total_amount))
        milestone.due_date = _parse_date(z_inv.get("due_date"))
        milestone.last_synced_at = datetime.now(timezone.utc)
        affected_deal_ids.add(milestone.deal_sync_id)

    db.commit()

    crm_updates = 0
    for deal_sync_id in affected_deal_ids:
        ds = db.query(DealSync).filter_by(id=deal_sync_id).first()
        if not ds:
            continue
        try:
            if _sync_single_deal_to_crm(db, crm, ds):
                crm_updates += 1
        except Exception as exc:
            ds.last_error = f"CRM write failed: {exc}"
            db.commit()

    return {
        "invoices_checked": len(zoho_invoices),
        "deals_affected": len(affected_deal_ids),
        "crm_deals_updated": crm_updates,
    }