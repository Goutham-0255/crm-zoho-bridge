import time
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.services.audit_log import (
    PermanentApiError,
    TransientApiError,
    record_integration_log,
)


HUBSPOT_BASE_URL = "https://api.hubapi.com"


class HubSpotClient:
    def __init__(self, db: Session, sync_run_id: Optional[str] = None):
        self.db = db
        self.settings = get_settings()
        self.sync_run_id = sync_run_id

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[dict[str, Any]] = None,
        json_body: Optional[dict[str, Any]] = None,
        crm_deal_id: Optional[str] = None,
    ) -> dict[str, Any]:
        url = f"{HUBSPOT_BASE_URL}{path}"
        headers = {
            "Authorization": f"Bearer {self.settings.hubspot_access_token}",
            "Content-Type": "application/json",
        }

        start = time.monotonic()
        try:
            with httpx.Client(timeout=25.0) as client:
                resp = client.request(method, url, params=params, json=json_body, headers=headers)
        except httpx.RequestError as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            record_integration_log(
                self.db,
                system="HUBSPOT",
                direction="OUTBOUND",
                method=method,
                endpoint=path,
                duration_ms=duration_ms,
                crm_deal_id=crm_deal_id,
                sync_run_id=self.sync_run_id,
                request_payload=json_body or params,
                error_message=str(exc),
            )
            raise TransientApiError(f"HubSpot network error: {exc}") from exc

        duration_ms = int((time.monotonic() - start) * 1000)
        body = resp.json() if resp.content else {}

        record_integration_log(
            self.db,
            system="HUBSPOT",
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

        if resp.status_code == 429 or resp.status_code >= 500:
            raise TransientApiError(f"HubSpot transient error {resp.status_code}: {body}")
        if resp.status_code >= 400:
            raise PermanentApiError(f"HubSpot API error {resp.status_code}: {body}")

        return body

    def get_deal(self, deal_id: str) -> dict[str, Any]:
        props = "dealname,dealstage,amount,deal_currency_code,hs_lastmodifieddate"
        return self.request(
            "GET",
            f"/crm/v3/objects/deals/{deal_id}",
            params={"properties": props, "associations": "companies,line_items"},
            crm_deal_id=deal_id,
        )

    def get_company(self, company_id: str, crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        return self.request(
            "GET",
            f"/crm/v3/objects/companies/{company_id}",
            params={"properties": "name,domain,email,tax_id"},
            crm_deal_id=crm_deal_id,
        )

    def get_line_item(self, line_item_id: str, crm_deal_id: Optional[str] = None) -> dict[str, Any]:
        return self.request(
            "GET",
            f"/crm/v3/objects/line_items/{line_item_id}",
            params={"properties": "name,hs_sku,hs_product_id,quantity,price,amount"},
            crm_deal_id=crm_deal_id,
        )

    def search_closed_won_deals(self, modified_after_ms: Optional[int] = None) -> list[dict[str, Any]]:
        filters = [{"propertyName": "dealstage", "operator": "EQ", "value": "closedwon"}]
        if modified_after_ms is not None:
            filters.append({"propertyName": "hs_lastmodifieddate", "operator": "GTE", "value": str(modified_after_ms)})

        payload = {
            "filterGroups": [{"filters": filters}],
            "properties": ["dealname", "dealstage", "amount", "deal_currency_code", "hs_lastmodifieddate"],
            "limit": 100,
        }
        data = self.request("POST", "/crm/v3/objects/deals/search", json_body=payload)
        return data.get("results", [])

    def update_deal_properties(self, deal_id: str, properties: dict[str, Any]) -> dict[str, Any]:
        return self.request(
            "PATCH",
            f"/crm/v3/objects/deals/{deal_id}",
            json_body={"properties": properties},
            crm_deal_id=deal_id,
        )