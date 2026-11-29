import time
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.clients.zoho_client import ZohoBooksClient
from app.config import get_settings
from app.services.audit_log import (
    PermanentApiError,
    TransientApiError,
    record_integration_log,
)


class ZohoCrmClient:
    """Zoho CRM v6 REST API client sharing OAuth2 token management with ZohoBooksClient."""

    def __init__(self, db: Session, sync_run_id: Optional[str] = None):
        self.db = db
        self.settings = get_settings()
        self.sync_run_id = sync_run_id
        self._oauth = ZohoBooksClient(db, sync_run_id=sync_run_id)

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        crm_deal_id: Optional[str] = None,
    ) -> dict[str, Any]:
        url = f"{self.settings.zoho_crm_base_url}{path}"
        refreshed_once = False

        for attempt in range(3):
            token = self._oauth._get_access_token(force_refresh=refreshed_once)
            headers = {"Authorization": f"Zoho-oauthtoken {token}"}

            start = time.monotonic()
            try:
                with httpx.Client(timeout=25.0) as client:
                    resp = client.request(method, url, params=params, json=json_body, headers=headers)
            except httpx.RequestError as exc:
                duration_ms = int((time.monotonic() - start) * 1000)
                record_integration_log(
                    self.db,
                    system="ZOHO_CRM",
                    direction="OUTBOUND",
                    method=method,
                    endpoint=path,
                    duration_ms=duration_ms,
                    crm_deal_id=crm_deal_id,
                    sync_run_id=self.sync_run_id,
                    request_payload=json_body or params,
                    error_message=str(exc),
                )
                raise TransientApiError(f"Zoho CRM network error: {exc}") from exc

            duration_ms = int((time.monotonic() - start) * 1000)
            body = resp.json() if resp.content else {}

            record_integration_log(
                self.db,
                system="ZOHO_CRM",
                direction="OUTBOUND",
                method=method,
                endpoint=path,
                status_code=resp.status_code,
                duration_ms=duration_ms,
                crm_deal_id=crm_deal_id,
                sync_run_id=self.sync_run_id,
                request_payload=json_body or params,
                response_payload=body,
                error_message=body.get("message") if resp.status_code >= 400 else None,
            )

            if resp.status_code == 401 and not refreshed_once:
                refreshed_once = True
                continue
            if resp.status_code == 429 or resp.status_code >= 500:
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                raise TransientApiError(f"Zoho CRM transient error {resp.status_code}: {body}")
            if resp.status_code >= 400:
                raise PermanentApiError(f"Zoho CRM API error {resp.status_code}: {body}")

            return body

        raise TransientApiError("Zoho CRM request failed after retries")

    def get_deal(self, deal_id: str) -> dict[str, Any]:
        data = self.request("GET", f"/Deals/{deal_id}", crm_deal_id=deal_id)
        records = data.get("data", [])
        if not records:
            raise PermanentApiError(f"Deal {deal_id} not found in Zoho CRM")
        return records[0]

    def get_deal_products(self, deal_id: str) -> list[dict[str, Any]]:
        try:
            data = self.request("GET", f"/Deals/{deal_id}/Products", crm_deal_id=deal_id)
            return data.get("data", [])
        except PermanentApiError:
            return []

    def get_account(self, account_id: str, crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        data = self.request("GET", f"/Accounts/{account_id}", crm_deal_id=crm_deal_id)
        records = data.get("data", [])
        if not records:
            raise PermanentApiError(f"Account {account_id} not found in Zoho CRM")
        return records[0]

    def search_closed_won_deals(self) -> list[dict[str, Any]]:
        try:
            data = self.request(
                "GET",
                "/Deals/search",
                params={"criteria": "(Stage:equals:Closed Won)"},
            )
            return data.get("data", [])
        except PermanentApiError:
            return []

    def update_deal_properties(self, deal_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        return self.request(
            "PUT",
            f"/Deals/{deal_id}",
            json_body={"data": [properties]},
            crm_deal_id=deal_id,
        )
