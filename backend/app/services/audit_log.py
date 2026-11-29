import json
from typing import Any, Optional
from sqlalchemy.orm import Session

from app.models import IntegrationLog


class TransientApiError(Exception):
    """Temporary failure (429, 5xx, timeout, network) — safe to retry."""


class PermanentApiError(Exception):
    """Permanent failure (400, 403, 404, validation) — stop and surface to user."""


def _summarize(data: Any, max_len: int = 1500) -> Optional[str]:
    if data is None:
        return None
    if isinstance(data, str):
        text = data
    else:
        try:
            text = json.dumps(data, default=str)
        except Exception:
            text = str(data)
    return text[:max_len] + ("..." if len(text) > max_len else "")


def record_integration_log(
    db: Session,
    *,
    system: str,
    direction: str,
    method: str,
    endpoint: str,
    status_code: Optional[int] = None,
    duration_ms: Optional[int] = None,
    crm_deal_id: Optional[str] = None,
    sync_run_id: Optional[str] = None,
    request_payload: Any = None,
    response_payload: Any = None,
    error_message: Optional[str] = None,
) -> IntegrationLog:
    entry = IntegrationLog(
        crm_deal_id=crm_deal_id,
        system=system,
        direction=direction,
        method=method.upper(),
        endpoint=endpoint,
        status_code=status_code,
        duration_ms=duration_ms,
        sync_run_id=sync_run_id,
        request_summary=_summarize(request_payload),
        response_summary=_summarize(response_payload),
        error_message=_summarize(error_message, max_len=1000),
    )
    db.add(entry)
    db.commit()
    return entry