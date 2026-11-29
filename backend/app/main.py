import json
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.clients.zoho_crm_client import ZohoCrmClient
from app.clients.zoho_client import ZohoBooksClient
from app.config import get_settings
from app.database import Base, SessionLocal, engine, get_db
from app.domain.money import (
    InvoiceRecord,
    compute_customer_aging,
    compute_deal_financial_summary,
)
from app.models import (
    CustomerMatchReview,
    DealSync,
    IntegrationLog,
    ItemMapping,
    MilestoneInvoice,
    ProcessedEvent,
)
from app.services.audit_log import record_integration_log
from app.services.sync_crm_to_zoho import create_milestone_invoice, sync_deal_to_zoho
from app.services.sync_zoho_to_crm import sync_zoho_to_crm


settings = get_settings()
security = HTTPBasic()
scheduler = BackgroundScheduler()


def verify_reviewer(credentials: HTTPBasicCredentials = Depends(security)) -> str:
    valid_user = secrets.compare_digest(credentials.username, settings.admin_username)
    valid_pass = secrets.compare_digest(credentials.password, settings.admin_password)
    if not (valid_user and valid_pass):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials.username


def run_background_catchup_sync() -> None:
    """Periodic catch-up job: retry transient failures, poll Zoho CRM, and sync Zoho -> CRM."""
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        due_retries = (
            db.query(DealSync)
            .filter(DealSync.sync_status == "FAILED_TRANSIENT")
            .filter((DealSync.next_retry_at == None) | (DealSync.next_retry_at <= now))
            .all()
        )
        for ds in due_retries:
            try:
                sync_deal_to_zoho(db, ds.crm_deal_id, raise_milestone=1)
            except Exception:
                pass

        if settings.zoho_refresh_token:
            try:
                crm = ZohoCrmClient(db)
                for deal in crm.search_closed_won_deals():
                    deal_id = str(deal["id"])
                    existing = db.query(DealSync).filter_by(crm_deal_id=deal_id).first()
                    if not existing or existing.sync_status == "PENDING":
                        try:
                            sync_deal_to_zoho(db, deal_id, raise_milestone=1)
                        except Exception:
                            pass
            except Exception:
                pass

        if settings.zoho_refresh_token and settings.zoho_org_id:
            try:
                since_iso = (now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%S%z")
                sync_zoho_to_crm(db, modified_since_iso=since_iso)
            except Exception:
                pass
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    if not scheduler.running:
        scheduler.add_job(
            run_background_catchup_sync,
            "interval",
            seconds=settings.sync_interval_seconds,
            id="catchup_sync",
            replace_existing=True,
        )
        scheduler.start()
    yield
    if scheduler.running:
        scheduler.shutdown(wait=False)


app = FastAPI(title="Bridge", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "zoho_region": settings.zoho_region}


# --- Webhooks (non-blocking + idempotent) ---


def _bg_sync_deal(crm_deal_id: str) -> None:
    db = SessionLocal()
    try:
        sync_deal_to_zoho(db, crm_deal_id, raise_milestone=1)
    except Exception:
        pass
    finally:
        db.close()


def _bg_sync_zoho() -> None:
    db = SessionLocal()
    try:
        sync_zoho_to_crm(db)
    except Exception:
        pass
    finally:
        db.close()


@app.post("/webhooks/crm", status_code=202)
@app.post("/webhooks/hubspot", status_code=202)
async def crm_webhook(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    payload = await request.json()
    events = payload if isinstance(payload, list) else [payload]
    queued = 0

    for ev in events:
        event_id = str(ev.get("eventId") or ev.get("id") or f"crm-{hash(json.dumps(ev, sort_keys=True))}")
        if db.query(ProcessedEvent).filter_by(event_id=event_id).first():
            continue

        db.add(
            ProcessedEvent(
                event_id=event_id,
                source="ZOHO_CRM",
                event_type=str(ev.get("subscriptionType") or ev.get("event_type") or "deal.closedWon"),
                payload_json=json.dumps(ev)[:2000],
            )
        )
        db.commit()

        deal_id = str(ev.get("objectId") or ev.get("deal_id") or ev.get("id") or "")
        record_integration_log(
            db,
            system="ZOHO_CRM",
            direction="INBOUND",
            method="POST",
            endpoint="/webhooks/crm",
            status_code=202,
            crm_deal_id=deal_id or None,
            request_payload=ev,
        )
        if deal_id:
            background_tasks.add_task(_bg_sync_deal, deal_id)
            queued += 1

    return {"accepted": True, "queued_deals": queued}


@app.post("/webhooks/zoho", status_code=202)
async def zoho_webhook(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    payload = await request.json()
    record_integration_log(
        db,
        system="ZOHO",
        direction="INBOUND",
        method="POST",
        endpoint="/webhooks/zoho",
        status_code=202,
        request_payload=payload,
    )
    background_tasks.add_task(_bg_sync_zoho)
    return {"accepted": True}


# --- Dashboard & Operations APIs (Protected) ---


@app.get("/api/auth/me")
def auth_me(username: str = Depends(verify_reviewer)):
    return {"username": username}


@app.get("/api/deals")
def list_deals(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    deals = db.query(DealSync).order_by(DealSync.updated_at.desc()).all()
    result = []
    for ds in deals:
        inv_records = [
            InvoiceRecord(
                invoice_id=m.zoho_invoice_id or f"pending-{m.milestone_number}",
                invoice_number=m.invoice_number or f"M{m.milestone_number}",
                total=m.total_amount,
                balance=m.balance if m.balance is not None else m.total_amount,
                due_date=m.due_date,
                status=m.status,
                crm_deal_id=ds.crm_deal_id,
            )
            for m in ds.milestones
            if m.zoho_invoice_id is not None
        ]
        summary = compute_deal_financial_summary(ds.sales_order_total or 0, inv_records)
        result.append(
            {
                "id": ds.id,
                "crm_deal_id": ds.crm_deal_id,
                "deal_name": ds.deal_name,
                "crm_company_name": ds.crm_company_name,
                "currency": ds.currency,
                "net_amount": str(ds.net_amount),
                "sales_order_total": str(summary.sales_order_total),
                "zoho_customer_id": ds.zoho_customer_id,
                "zoho_customer_name": ds.zoho_customer_name,
                "zoho_sales_order_id": ds.zoho_sales_order_id,
                "zoho_sales_order_number": ds.zoho_sales_order_number,
                "sync_status": ds.sync_status,
                "last_error": ds.last_error,
                "retry_count": ds.retry_count,
                "percentage_invoiced": str(summary.percentage_invoiced),
                "percentage_collected": str(summary.percentage_collected),
                "amount_invoiced_unpaid": str(summary.amount_invoiced_unpaid),
                "amount_not_yet_invoiced": str(summary.amount_not_yet_invoiced),
                "next_due_date": summary.next_due_date.isoformat() if summary.next_due_date else None,
                "is_overdue": summary.is_overdue,
                "milestones": [
                    {
                        "milestone_number": m.milestone_number,
                        "label": m.label,
                        "percentage": str(m.percentage),
                        "total_amount": str(m.total_amount),
                        "zoho_invoice_id": m.zoho_invoice_id,
                        "invoice_number": m.invoice_number,
                        "status": m.status,
                        "balance": str(m.balance) if m.balance is not None else None,
                        "due_date": m.due_date.isoformat() if m.due_date else None,
                    }
                    for m in sorted(ds.milestones, key=lambda x: x.milestone_number)
                ],
            }
        )
    return result


@app.post("/api/deals/{crm_deal_id}/sync")
def trigger_deal_sync(crm_deal_id: str, db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    ds = sync_deal_to_zoho(db, crm_deal_id, raise_milestone=1)
    return {"crm_deal_id": ds.crm_deal_id, "sync_status": ds.sync_status, "last_error": ds.last_error}


@app.post("/api/deals/{crm_deal_id}/milestones/{milestone_number}")
def raise_milestone(
    crm_deal_id: str,
    milestone_number: int,
    db: Session = Depends(get_db),
    _: str = Depends(verify_reviewer),
):
    if milestone_number not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="milestone_number must be 1, 2, or 3")
    ds = db.query(DealSync).filter_by(crm_deal_id=crm_deal_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Deal not found")
    zoho = ZohoBooksClient(db)
    ms = create_milestone_invoice(db, zoho, ds, milestone_number)
    return {"milestone_number": ms.milestone_number, "zoho_invoice_id": ms.zoho_invoice_id, "status": ms.status}


@app.get("/api/reviews")
def list_open_reviews(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    reviews = db.query(CustomerMatchReview).filter_by(status="OPEN").order_by(CustomerMatchReview.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "crm_deal_id": r.deal_sync.crm_deal_id,
            "deal_name": r.deal_sync.deal_name,
            "crm_company_name": r.crm_company_name,
            "candidates": json.loads(r.candidates_json),
            "created_at": r.created_at.isoformat(),
        }
        for r in reviews
    ]


class ResolveReviewBody(BaseModel):
    selected_zoho_customer_id: str
    selected_zoho_customer_name: Optional[str] = None


@app.post("/api/reviews/{review_id}/resolve")
def resolve_customer_review(
    review_id: int,
    body: ResolveReviewBody,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: str = Depends(verify_reviewer),
):
    review = db.query(CustomerMatchReview).filter_by(id=review_id, status="OPEN").first()
    if not review:
        raise HTTPException(status_code=404, detail="Open review not found")

    review.status = "RESOLVED"
    review.selected_zoho_customer_id = body.selected_zoho_customer_id
    review.resolved_at = datetime.now(timezone.utc)

    ds = review.deal_sync
    ds.zoho_customer_id = body.selected_zoho_customer_id
    ds.zoho_customer_name = body.selected_zoho_customer_name
    ds.sync_status = "PENDING"
    ds.last_error = None
    db.commit()

    background_tasks.add_task(_bg_sync_deal, ds.crm_deal_id)
    return {"resolved": True, "crm_deal_id": ds.crm_deal_id}


class ItemMappingBody(BaseModel):
    crm_product_id: str
    crm_name: str
    zoho_item_id: str
    crm_sku: Optional[str] = None
    zoho_item_name: Optional[str] = None


@app.get("/api/item-mappings")
def list_item_mappings(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    rows = db.query(ItemMapping).order_by(ItemMapping.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "crm_product_id": r.crm_product_id,
            "crm_sku": r.crm_sku,
            "crm_name": r.crm_name,
            "zoho_item_id": r.zoho_item_id,
            "zoho_item_name": r.zoho_item_name,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/api/item-mappings")
def create_item_mapping(body: ItemMappingBody, db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    existing = db.query(ItemMapping).filter_by(crm_product_id=body.crm_product_id).first()
    if existing:
        existing.crm_name = body.crm_name
        existing.crm_sku = body.crm_sku
        existing.zoho_item_id = body.zoho_item_id
        existing.zoho_item_name = body.zoho_item_name
    else:
        db.add(ItemMapping(**body.model_dump()))
    db.commit()
    return {"saved": True, "crm_product_id": body.crm_product_id, "zoho_item_id": body.zoho_item_id}


@app.delete("/api/item-mappings/{mapping_id}")
def delete_item_mapping(mapping_id: int, db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    row = db.query(ItemMapping).filter_by(id=mapping_id).first()
    if not row:
        raise HTTPException(status_code=404, detail="Item mapping not found")
    db.delete(row)
    db.commit()
    return {"deleted": True}


@app.get("/api/zoho/items")
def list_zoho_items(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    if not (settings.zoho_refresh_token and settings.zoho_org_id):
        return []
    try:
        zoho = ZohoBooksClient(db)
        items = zoho.list_items()
        return [
            {
                "item_id": str(i["item_id"]),
                "name": i.get("name", ""),
                "sku": i.get("sku"),
                "rate": i.get("rate"),
            }
            for i in items
        ]
    except Exception:
        return []


@app.get("/api/collections")
def collections_view(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    deals = db.query(DealSync).filter(DealSync.zoho_customer_id != None).all()
    by_customer: dict[str, dict] = {}

    for ds in deals:
        cid = ds.zoho_customer_id or ds.crm_company_name
        if cid not in by_customer:
            by_customer[cid] = {
                "customer_id": cid,
                "customer_name": ds.zoho_customer_name or ds.crm_company_name,
                "invoices": [],
                "deal_ids": set(),
            }
        for m in ds.milestones:
            if m.zoho_invoice_id:
                by_customer[cid]["invoices"].append(
                    InvoiceRecord(
                        invoice_id=m.zoho_invoice_id,
                        invoice_number=m.invoice_number or f"M{m.milestone_number}",
                        total=m.total_amount,
                        balance=m.balance if m.balance is not None else m.total_amount,
                        due_date=m.due_date,
                        status=m.status,
                        crm_deal_id=ds.crm_deal_id,
                    )
                )
                if m.balance and m.balance > 0 and m.status not in ("void", "voided", "deleted"):
                    by_customer[cid]["deal_ids"].add(ds.crm_deal_id)

    rows = []
    for cid, bundle in by_customer.items():
        aging = compute_customer_aging(cid, bundle["customer_name"], bundle["invoices"])
        rows.append(
            {
                "customer_id": aging.customer_id,
                "customer_name": aging.customer_name,
                "outstanding_total": str(aging.outstanding_total),
                "current": str(aging.current),
                "bucket_1_30": str(aging.bucket_1_30),
                "bucket_31_60": str(aging.bucket_31_60),
                "bucket_61_90": str(aging.bucket_61_90),
                "bucket_90_plus": str(aging.bucket_90_plus),
                "oldest_unpaid_invoice_number": aging.oldest_unpaid_invoice_number,
                "oldest_unpaid_due_date": aging.oldest_unpaid_due_date.isoformat() if aging.oldest_unpaid_due_date else None,
                "deal_ids": sorted(bundle["deal_ids"]),
            }
        )
    return sorted(rows, key=lambda r: float(r["outstanding_total"]), reverse=True)


@app.get("/api/logs")
def list_integration_logs(
    crm_deal_id: Optional[str] = Query(default=None),
    system: Optional[str] = Query(default=None),
    limit: int = Query(default=100, le=500),
    db: Session = Depends(get_db),
    _: str = Depends(verify_reviewer),
):
    q = db.query(IntegrationLog)
    if crm_deal_id:
        q = q.filter(IntegrationLog.crm_deal_id == crm_deal_id)
    if system:
        q = q.filter(IntegrationLog.system == system.upper())
    logs = q.order_by(IntegrationLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": log.id,
            "crm_deal_id": log.crm_deal_id,
            "system": log.system,
            "direction": log.direction,
            "method": log.method,
            "endpoint": log.endpoint,
            "status_code": log.status_code,
            "duration_ms": log.duration_ms,
            "sync_run_id": log.sync_run_id,
            "request_summary": log.request_summary,
            "response_summary": log.response_summary,
            "error_message": log.error_message,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]


@app.get("/api/metrics/api-calls")
def api_call_metrics(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    per_deal = (
        db.query(IntegrationLog.crm_deal_id, func.count(IntegrationLog.id))
        .filter(IntegrationLog.system == "ZOHO", IntegrationLog.crm_deal_id != None)
        .group_by(IntegrationLog.crm_deal_id)
        .all()
    )
    total_zoho = db.query(func.count(IntegrationLog.id)).filter(IntegrationLog.system == "ZOHO").scalar()
    total_crm = db.query(func.count(IntegrationLog.id)).filter(IntegrationLog.system == "ZOHO_CRM").scalar()
    return {
        "total_zoho_calls": total_zoho,
        "total_crm_calls": total_crm,
        "total_hubspot_calls": total_crm,
        "zoho_calls_per_deal": [{"crm_deal_id": d, "calls": c} for d, c in per_deal],
    }


@app.post("/api/sync/run")
def manual_sync_run(db: Session = Depends(get_db), _: str = Depends(verify_reviewer)):
    crm_checked = 0
    crm_synced = 0
    if settings.zoho_refresh_token:
        try:
            crm = ZohoCrmClient(db)
            for deal in crm.search_closed_won_deals():
                crm_checked += 1
                deal_id = str(deal["id"])
                existing = db.query(DealSync).filter_by(crm_deal_id=deal_id).first()
                if not existing or existing.sync_status in ("PENDING", "UNMAPPED_ITEMS"):
                    try:
                        sync_deal_to_zoho(db, deal_id, raise_milestone=1)
                        crm_synced += 1
                    except Exception:
                        pass
        except Exception:
            pass

    zoho_summary = sync_zoho_to_crm(db) if (settings.zoho_refresh_token and settings.zoho_org_id) else {
        "invoices_checked": 0,
        "deals_affected": 0,
        "crm_deals_updated": 0,
    }
    return {
        "crm_to_zoho": {"closed_won_checked": crm_checked, "new_deals_synced": crm_synced},
        "zoho_to_crm": zoho_summary,
    }