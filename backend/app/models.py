from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DealSync(Base):
    __tablename__ = "deal_syncs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    crm_deal_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    deal_name: Mapped[str] = mapped_column(String(255))
    deal_stage: Mapped[str] = mapped_column(String(100), default="closedwon")

    crm_company_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    crm_company_name: Mapped[str] = mapped_column(String(255))
    crm_company_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    crm_company_tax_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    net_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    vat_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("5.00"))
    currency: Mapped[str] = mapped_column(String(10), default="AED")

    zoho_customer_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    zoho_customer_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    zoho_sales_order_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, unique=True)
    zoho_sales_order_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    sales_order_total: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)

    # PENDING, AWAITING_CUSTOMER_REVIEW, UNMAPPED_ITEMS, SALES_ORDER_CREATED,
    # COMPLETED, FAILED_TRANSIENT, FAILED_PERMANENT
    sync_status: Mapped[str] = mapped_column(String(50), default="PENDING", index=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_crm_payload_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    milestones: Mapped[list["MilestoneInvoice"]] = relationship(
        back_populates="deal_sync", cascade="all, delete-orphan"
    )
    customer_reviews: Mapped[list["CustomerMatchReview"]] = relationship(
        back_populates="deal_sync", cascade="all, delete-orphan"
    )


class MilestoneInvoice(Base):
    __tablename__ = "milestone_invoices"
    __table_args__ = (
        UniqueConstraint("deal_sync_id", "milestone_number", name="uq_deal_milestone"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deal_sync_id: Mapped[int] = mapped_column(ForeignKey("deal_syncs.id", ondelete="CASCADE"), index=True)
    milestone_number: Mapped[int] = mapped_column(Integer)  # 1, 2, or 3
    label: Mapped[str] = mapped_column(String(100))
    percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    net_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    vat_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))

    zoho_invoice_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, unique=True)
    invoice_number: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="not_created")  # not_created, draft, sent, paid, partially_paid, overdue, void
    balance: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    deal_sync: Mapped["DealSync"] = relationship(back_populates="milestones")


class CustomerMatchReview(Base):
    __tablename__ = "customer_match_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    deal_sync_id: Mapped[int] = mapped_column(ForeignKey("deal_syncs.id", ondelete="CASCADE"), index=True)
    crm_company_name: Mapped[str] = mapped_column(String(255))
    candidates_json: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="OPEN", index=True)  # OPEN, RESOLVED
    selected_zoho_customer_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    deal_sync: Mapped["DealSync"] = relationship(back_populates="customer_reviews")


class ItemMapping(Base):
    __tablename__ = "item_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    crm_product_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    crm_sku: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    crm_name: Mapped[str] = mapped_column(String(255))
    zoho_item_id: Mapped[str] = mapped_column(String(128))
    zoho_item_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class IntegrationLog(Base):
    __tablename__ = "integration_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    crm_deal_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    system: Mapped[str] = mapped_column(String(30), index=True)  # ZOHO or HUBSPOT
    direction: Mapped[str] = mapped_column(String(20))  # OUTBOUND or INBOUND
    method: Mapped[str] = mapped_column(String(16))
    endpoint: Mapped[str] = mapped_column(String(500))
    status_code: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sync_run_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    request_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class OAuthToken(Base):
    __tablename__ = "oauth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(50), unique=True)  # e.g. "zoho_books"
    access_token: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProcessedEvent(Base):
    __tablename__ = "processed_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    source: Mapped[str] = mapped_column(String(30))  # HUBSPOT or ZOHO
    event_type: Mapped[str] = mapped_column(String(100))
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)