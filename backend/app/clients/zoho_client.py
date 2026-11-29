import time
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import OAuthToken
from app.services.audit_log import (
    PermanentApiError,
    TransientApiError,
    record_integration_log,
)


class ZohoBooksClient:
    def __init__(self, db: Session, sync_run_id: Optional[str] = None):
        self.db = db
        self.settings = get_settings()
        self.sync_run_id = sync_run_id
        self._last_request_ts: float = 0.0

    def _throttle(self) -> None:
        min_gap = self.settings.zoho_min_request_interval_ms / 1000.0
        elapsed = time.monotonic() - self._last_request_ts
        if elapsed < min_gap:
            time.sleep(min_gap - elapsed)
        self._last_request_ts = time.monotonic()

    def _get_access_token(self, force_refresh: bool = False) -> str:
        token_row = self.db.query(OAuthToken).filter_by(provider="zoho_books").first()
        now = datetime.now(timezone.utc)

        if not force_refresh and token_row:
            expires_at = token_row.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at > now + timedelta(seconds=120):
                return token_row.access_token

        url = f"{self.settings.zoho_accounts_base_url}/oauth/v2/token"
        params = {
            "refresh_token": self.settings.zoho_refresh_token,
            "client_id": self.settings.zoho_client_id,
            "client_secret": self.settings.zoho_client_secret,
            "grant_type": "refresh_token",
        }
        start = time.monotonic()
        try:
            with httpx.Client(timeout=20.0) as client:
                resp = client.post(url, params=params)
        except httpx.RequestError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            record_integration_log(
                self.db,
                system="ZOHO",
                direction="OUTBOUND",
                method="POST",
                endpoint="/oauth/v2/token",
                duration_ms=duration_ms,
                sync_run_id=self.sync_run_id,
                error_message=str(exc),
            )
            raise TransientApiError(f"Zoho OAuth network error: {exc}") from exc

        duration_ms = int((time.monotonic() - start) * 1000)
        data = resp.json() if resp.content else {}

        if resp.status_code >= 500:
            record_integration_log(
                self.db,
                system="ZOHO",
                direction="OUTBOUND",
                method="POST",
                endpoint="/oauth/v2/token",
                status_code=resp.status_code,
                duration_ms=duration_ms,
                sync_run_id=self.sync_run_id,
                error_message=str(data),
            )
            raise TransientApiError(f"Zoho OAuth 5xx: {resp.status_code}")

        if resp.status_code != 200 or "access_token" not in data:
            record_integration_log(
                self.db,
                system="ZOHO",
                direction="OUTBOUND",
                method="POST",
                endpoint="/oauth/v2/token",
                status_code=resp.status_code,
                duration_ms=duration_ms,
                sync_run_id=self.sync_run_id,
                error_message=str(data),
            )
            raise PermanentApiError(f"Zoho OAuth refresh failed: {data}")

        expires_in = int(data.get("expires_in", 3600))
        expires_at = now + timedelta(seconds=expires_in)

        if token_row:
            token_row.access_token = data["access_token"]
            token_row.expires_at = expires_at
        else:
            token_row = OAuthToken(
                provider="zoho_books",
                access_token=data["access_token"],
                expires_at=expires_at,
            )
            self.db.add(token_row)
        self.db.commit()

        record_integration_log(
            self.db,
            system="ZOHO",
            direction="OUTBOUND",
            method="POST",
            endpoint="/oauth/v2/token",
            status_code=200,
            duration_ms=duration_ms,
            sync_run_id=self.sync_run_id,
            response_payload={"token_refreshed": True, "expires_in": expires_in},
        )
        return data["access_token"]

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        crm_deal_id: Optional[str] = None,
        max_rate_retries: int = 3,
    ) -> dict[str, Any]:
        query = dict(params or {})
        query["organization_id"] = self.settings.zoho_org_id
        url = f"{self.settings.zoho_books_base_url}{path}"

        refreshed_once = False
        for attempt in range(max_rate_retries + 1):
            self._throttle()
            token = self._get_access_token(force_refresh=refreshed_once)
            headers = {"Authorization": f"Zoho-oauthtoken {token}"}

            start = time.monotonic()
            try:
                with httpx.Client(timeout=30.0) as client:
                    resp = client.request(method, url, params=query, json=json_body, headers=headers)
            except httpx.RequestError as exc:
                duration_ms = int((time.monotonic() - start) * 1000)
                record_integration_log(
                    self.db,
                    system="ZOHO",
                    direction="OUTBOUND",
                    method=method,
                    endpoint=path,
                    duration_ms=duration_ms,
                    crm_deal_id=crm_deal_id,
                    sync_run_id=self.sync_run_id,
                    request_payload=json_body or query,
                    error_message=str(exc),
                )
                raise TransientApiError(f"Zoho request error: {exc}") from exc

            duration_ms = int((time.monotonic() - start) * 1000)
            body = resp.json() if resp.content else {}

            record_integration_log(
                self.db,
                system="ZOHO",
                direction="OUTBOUND",
                method=method,
                endpoint=path,
                status_code=resp.status_code,
                duration_ms=duration_ms,
                crm_deal_id=crm_deal_id,
                sync_run_id=self.sync_run_id,
                request_payload=json_body or query,
                response_payload=body,
                error_message=body.get("message") if resp.status_code >= 400 else None,
            )

            if resp.status_code == 401 and not refreshed_once:
                refreshed_once = True
                continue

            if resp.status_code == 429:
                if attempt < max_rate_retries:
                    retry_after = int(resp.headers.get("Retry-After", 2 ** (attempt + 1)))
                    time.sleep(min(retry_after, 30))
                    continue
                raise TransientApiError("Zoho Books rate limit (429) exceeded after retries")

            if resp.status_code >= 500:
                raise TransientApiError(f"Zoho server error {resp.status_code}: {body}")

            if resp.status_code >= 400 or (isinstance(body, dict) and body.get("code", 0) not in (0, None)):
                raise PermanentApiError(f"Zoho API error {resp.status_code}: {body}")

            return body

        raise TransientApiError("Zoho request failed after retries")

    # --- High-level Zoho Books operations ---

    def list_customers(self, crm_deal_id: Optional[str] = None) -> list[dict[str, Any]]:
        data = self.request("GET", "/contacts", params={"contact_type": "customer", "per_page": 200}, crm_deal_id=crm_deal_id)
        return data.get("contacts", [])

    def create_customer(self, payload: dict[str, Any], crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        data = self.request("POST", "/contacts", json_body=payload, crm_deal_id=crm_deal_id)
        return data["contact"]

    def list_items(self, crm_deal_id: Optional[str] = None) -> list[dict[str, Any]]:
        data = self.request("GET", "/items", params={"per_page": 200}, crm_deal_id=crm_deal_id)
        return data.get("items", [])

    def list_taxes(self, crm_deal_id: Optional[str] = None) -> list[dict[str, Any]]:
        data = self.request("GET", "/settings/taxes", crm_deal_id=crm_deal_id)
        return data.get("taxes", [])

    def list_currencies(self, crm_deal_id: Optional[str] = None) -> list[dict[str, Any]]:
        data = self.request("GET", "/settings/currencies", crm_deal_id=crm_deal_id)
        return data.get("currencies", [])

    def find_sales_order_by_reference(self, reference_number: str, crm_deal_id: Optional[str] = None) -> Optional[dict[str, Any]]:
        data = self.request("GET", "/salesorders", params={"reference_number": reference_number}, crm_deal_id=crm_deal_id)
        orders = data.get("salesorders", [])
        return orders[0] if orders else None

    def create_sales_order(self, payload: dict[str, Any], crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        data = self.request("POST", "/salesorders", json_body=payload, crm_deal_id=crm_deal_id)
        return data["salesorder"]

    def get_sales_order(self, salesorder_id: str, crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        data = self.request("GET", f"/salesorders/{salesorder_id}", crm_deal_id=crm_deal_id)
        return data["salesorder"]

    def find_invoice_by_reference(self, reference_number: str, crm_deal_id: Optional[str] = None) -> Optional[dict[str, Any]]:
        data = self.request("GET", "/invoices", params={"reference_number": reference_number}, crm_deal_id=crm_deal_id)
        invoices = data.get("invoices", [])
        return invoices[0] if invoices else None

    def create_invoice(self, payload: dict[str, Any], crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        data = self.request("POST", "/invoices", json_body=payload, crm_deal_id=crm_deal_id)
        return data["invoice"]

    def get_invoice(self, invoice_id: str, crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        data = self.request("GET", f"/invoices/{invoice_id}", crm_deal_id=crm_deal_id)
        return data["invoice"]

    def list_invoices(self, last_modified_time: Optional[str] = None, crm_deal_id: Optional[str] = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {"per_page": 200}
        if last_modified_time:
            params["last_modified_time"] = last_modified_time
        data = self.request("GET", "/invoices", params=params, crm_deal_id=crm_deal_id)
        return data.get("invoices", [])