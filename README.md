# Bridge — CRM ↔ Zoho Books Integration

**Bridge** is a custom, bidirectional integration between **Zoho CRM** and **Zoho Books** (built with FastAPI, SQLAlchemy, React, TypeScript, and Tailwind CSS — zero no-code automation tools).

When a deal hits **Closed Won** in Zoho CRM, Bridge resolves or creates the customer in Zoho Books (pausing for human review if ambiguous), strictly maps deal items (never guessing), creates a Sales Order with VAT, and splits billing into **50% / 30% / 20%** milestone invoices. Changes in Zoho Books (sent invoices, partial/full payments, overdue dates, voids) roll back into Zoho CRM and into Bridge's **Deals**, **Collections Aging**, **Integration Log**, and **Reviews & Mapping** views.

---

## Why Zoho CRM Free Edition (and How Free-Tier Limits Are Handled)

Zoho CRM Free Edition was chosen as the real CRM system (an adapter for HubSpot is also present in `backend/app/clients/hubspot_client.py`). Because Zoho CRM Free Edition omits the Products line-item module and custom fields:

1. **Line Items (`Description` convention):** Bridge checks `/Deals/{id}/Products` first and falls back to parsing `Description` lines formatted as `Item Name | Quantity | Unit Price` (e.g. `Enterprise Implementation | 1 | 120000`).
2. **CRM Rollups (`Next_Step` field):** Rather than requiring paid custom fields, Bridge owns and updates Zoho CRM's built-in `Next_Step` field (`<= 100` chars) with a compact summary (`SO:SO-00001|Tot:126000.00|Inv:100.00%|Pd:50.00%|Due:2026-12-29|OD:N`) — written **only when its SHA-256 hash changes**.

---

## Architecture Diagram

```mermaid
flowchart LR
    CRM["Zoho CRM (v6 REST API)"] -->|Webhook / Catch-up Poll| API["FastAPI Backend (Bridge)"]
    API -->|Queue Non-Blocking Task| ENG["Sync Engine (CRM -> Zoho)"]
    ENG -->|Read / Write| DB[("PostgreSQL / SQLite")]
    ENG -->|OAuth2 + Throttled REST| ZB["Zoho Books (v3 REST API)"]

    ZB -->|Webhook / Modified Poll| REV["Sync Engine (Zoho -> CRM)"]
    REV -->|Compute Rollups & Aging| DB
    REV -->|PUT Next_Step if hash changed| CRM

    UI["React Dashboard (Bridge UI)"] -->|Basic Auth REST| API
    API -->|Every API Call Logged| DB
```

### How Sales Orders Become Milestone Invoices

1. **Money & VAT Math (`app/domain/money.py`):** All calculations use `decimal.Decimal` with `ROUND_HALF_UP` to 2 decimal places (`AED 120,000.00 + 5% VAT = AED 126,000.00`).
2. **Exact 50 / 30 / 20 Split:**
   - **M1 (50% on signing):** `60,000.00` net + `3,000.00` VAT = `63,000.00`
   - **M2 (30% at go-live):** `36,000.00` net + `1,800.00` VAT = `37,800.00`
   - **M3 (20% 90 days after go-live):** absorbs any `0.01` rounding remainder (`gross - M1 - M2`) so `M1 + M2 + M3 == Sales Order Total` to the exact fil.
3. **Traceability & Crash Recovery:**
   - Sales Order uses `reference_number = CRM-{deal_id}`. Before creating a Sales Order, Bridge queries Zoho Books by reference number so a crash after creation never creates a duplicate on retry.
   - Milestone invoices link back via `salesorder_id` and `reference_number = CRM-{deal_id}-M{1|2|3}`.
   - M1 is raised automatically on Closed Won; M2 and M3 are raised on demand from the dashboard (or API `POST /api/deals/{id}/milestones/{n}`) when each project milestone is reached.

---

## Sequence Diagram (One Deal: Closed Won → Paid)

```mermaid
sequenceDiagram
    autonumber
    actor Sales as Sales Rep (Zoho CRM)
    participant Bridge as Bridge Backend
    participant DB as State & Audit DB
    participant Books as Zoho Books API

    Sales->>Bridge: Deal marked Closed Won (webhook / poll)
    Bridge-->>Sales: 202 Accepted (non-blocking)
    Bridge->>Books: GET /Deals/{id} + GET /Accounts/{id} (Zoho CRM)
    Bridge->>Books: GET /contacts & match customer
    alt Ambiguous match
        Bridge->>DB: Save CustomerMatchReview (AWAITING_CUSTOMER_REVIEW)
        Note over Bridge,DB: Pauses until human selects customer in Reviews tab
    else Single match or new
        Bridge->>Books: GET /items (strict SKU/name/explicit check)
        Bridge->>Books: GET /salesorders?reference_number=CRM-{id}
        Bridge->>Books: POST /salesorders (SO-00001)
        Bridge->>Books: POST /invoices (CRM-{id}-M1, 50%)
        Bridge->>DB: Persist DealSync, MilestoneInvoices, IntegrationLogs
    end
    Note over Books: Finance marks M1 sent & records payment
    Bridge->>Books: GET /invoices (webhook / catch-up poll)
    Bridge->>DB: Update invoice status/balance, compute rollups
    Bridge->>Books: PUT /Deals/{id} Next_Step (only if hash changed)
```

---

## Field-Mapping Table

| CRM Field (Zoho CRM) | Zoho Books Field | System of Record | Sync Direction | Notes |
| --- | --- | --- | --- | --- |
| `Deal.id` | `SalesOrder.reference_number` (`CRM-{id}`) | Zoho CRM | CRM → Books | Primary idempotency & traceability key |
| `Deal.Deal_Name` | `SalesOrder.notes` / Invoice line prefix | Zoho CRM | CRM → Books | Human-readable deal context |
| `Account.Account_Name` | `Contact.contact_name`, `company_name` | Zoho CRM | CRM → Books | Normalized (TRN → email → name → human review) |
| `Account.Email` / `Website` | `Contact.email` / `website` | Zoho CRM | CRM → Books | Matching & customer creation |
| `Deal.Amount` | `SalesOrder.total` (with 5% VAT) | Zoho CRM | CRM → Books | Split 50/30/20 across `MilestoneInvoice` rows |
| `Deal.Description` (`Name \| Qty \| Price`) | `SalesOrder.line_items` | Zoho CRM | CRM → Books | Strict mapping via `ItemMapping` / SKU / exact name |
| `Deal.Next_Step` (SO#, Tot, Inv%, Pd%, Due, OD) | `SalesOrder` + `Invoices` + `CustomerPayments` | **Zoho Books** | **Books → CRM** | Integration-owned rollup; SHA-256 hash-gated `PUT` |
| *(Dashboard only)* | `Invoice.status`, `balance`, `due_date` | **Zoho Books** | **Books → Dashboard** | Drives Deal detail & Collections Aging buckets |

---

## API Call Accounting

Measured directly from Bridge's `integration_logs` table against live Zoho Books:

- **One deal from Closed Won → Sales Order → 3 Milestone Invoices → Paid (`12–18` Zoho Books calls total):**
  - **Initial sync (Closed Won → Customer → SO → M1):** `10` Zoho Books calls (`GET /contacts`, optional `GET /settings/currencies` + `POST /contacts`, `GET /items`, `GET /settings/taxes`, `GET /salesorders?reference_number=...`, `POST /salesorders`, `GET /invoices?reference_number=...`, `GET /salesorders/{id}`, `POST /invoices`). *(OAuth refresh `POST /oauth/v2/token` runs once per hour and is cached in `oauth_tokens`.)*
  - **Raising M2 and M3:** `4` Zoho Books calls per milestone (`GET /invoices?reference_number=...`, `GET /settings/taxes`, `GET /salesorders/{id}`, `POST /invoices`), or fewer when `tax_id` is passed in-memory during a single run.
  - **Books → CRM sync after payment:** `1` Zoho Books call (`GET /invoices`) + `1` Zoho CRM write (`PUT /Deals/{id}`) only when the SHA-256 rollup hash changes.
- **No-op sync when nothing has changed:**
  - **1 Zoho Books API call** (`GET /invoices?last_modified_time=...` returning 0 updated invoices) and **0 Zoho CRM writes** (observed: `{'invoices_checked': 0, 'deals_affected': 0, 'crm_deals_updated': 0} | API calls: 1`).

---

## Section 5: Edge-Case Answers

1. **Zoho Books is unreachable for six hours on the last day of the month. What happens?**
   - Closing deals in Zoho CRM **never blocks** because webhooks return `202 Accepted` immediately and run asynchronously.
   - `ZohoBooksClient` catches network/5xx errors as `TransientApiError`, marks affected `DealSync` rows as `FAILED_TRANSIENT`, increments `retry_count`, and schedules exponential backoff (`next_retry_at = now + min(60, 2 ** retry_count)` minutes).
   - Once Zoho Books recovers, APScheduler's catch-up job (`run_background_catchup_sync`) automatically drains every due `FAILED_TRANSIENT` deal and polls Zoho Books (`modified_since_iso`) so zero month-end deals or invoices are lost. Reference-number lookups guarantee no duplicates even if a timeout occurred right after Zoho accepted a `POST`.

2. **The deal is reopened after the first invoice was sent. What should happen?**
   - **Never auto-void or auto-delete** an already-sent legal/tax invoice in Zoho Books (that breaks accounting audit trails and tax filings).
   - Keep the existing `DealSync`, `SalesOrder`, and sent Milestone 1 invoice intact; block any automatic generation of M2/M3 while the deal is not `Closed Won`, and surface a clear status/warning in Bridge and on the CRM deal so Sales & Finance coordinate manually (e.g., credit note / void if genuinely canceled).

3. **The deal amount changes after the sales order exists but before the second invoice.**
   - Do **not** silently mutate M1 (already issued) or regenerate the SO blindly.
   - Compare the new CRM amount against `DealSync.net_amount`: freeze M2/M3 auto-creation, flag the deal for Finance attention (`amount mismatch` / permanent review), and let Finance adjust the Sales Order or remaining unbilled milestones (recomputing remaining balance across M2/M3 or issuing a change-order SO) before manually triggering M2/M3.

4. **The CRM sends the same Closed Won event three times, out of order with an earlier stage change.**
   - **Event deduplication:** `ProcessedEvent` stores every `event_id` with a `UNIQUE` constraint so duplicate webhook deliveries are ignored immediately.
   - **Source-of-truth re-fetch:** Bridge ignores stale stage snapshots inside webhook payloads and always fetches the **current** deal state (`GET /Deals/{id}`) from Zoho CRM before syncing. If the deal is currently not `Closed Won`, it exits without creating books records (`IGNORED_NOT_WON`); if it is `Closed Won`, `DealSync.crm_deal_id` (`UNIQUE`) and `CRM-{deal_id}` reference-number checks ensure the Sales Order and M1 invoice are created **at most once**.

5. **An invoice is voided in Zoho Books and re-issued under a new number.**
   - `compute_deal_financial_summary()` and `compute_customer_aging()` explicitly exclude invoices with status `void`, `voided`, or `deleted`.
   - When Zoho Books emits the update (or on catch-up poll), `sync_zoho_to_crm` marks the voided milestone `void`, dropping its amount out of `percentage_invoiced`, `amount_invoiced_unpaid`, and customer aging immediately.
   - When the replacement invoice is issued in Zoho Books (linking the `CRM-{deal_id}-M{n}` reference or sales order), the next sync binds the new `invoice_id` / `invoice_number` and recalculates rollups without double-counting the voided amount.

6. **One payment is recorded against two invoices that belong to two different deals.**
   - Zoho Books automatically updates the `balance` and `status` (`paid` / `partially_paid`) on **each individual invoice** included in that `customerpayment`.
   - Because `sync_zoho_to_crm` polls `/invoices` (not payment headers) and keys each invoice back to its `MilestoneInvoice.deal_sync_id`, both Deal A and Deal B update independently with the exact applied amounts.

7. **You reach Zoho Books' daily API limit in the afternoon. What does Finance see?**
   - Requests are throttled (`ZOHO_MIN_REQUEST_INTERVAL_MS=650`) and `429` responses retry with `Retry-After` backoff before raising `TransientApiError`.
   - Finance sees every failed/rate-limited `429` call in the **Integration Log** tab, sees newly closed deals clearly marked **`Retrying`** (`FAILED_TRANSIENT`) in the **Deals** tab (no silent drops!), and continues seeing all already-synced Sales Orders, invoices, and **Collections Aging** from the local PostgreSQL/SQLite snapshot while queued deals wait for quota reset.

---

## Setup & Running Locally

### Prerequisites
- Python 3.12+
- Node.js 20+
- Zoho CRM + Zoho Books accounts (same region, OAuth refresh token with scopes `ZohoBooks.fullaccess.all,ZohoCRM.modules.ALL,ZohoCRM.settings.ALL`)

### 1. Backend
```bash
cd backend
python -m venv .venv
.venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # fill in ZOHO_* and ADMIN_PASSWORD
uvicorn app.main:app --reload --port 8000
```

### 2. Automated Tests
```bash
cd backend
pytest tests -v
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` and sign in with `ADMIN_USERNAME` / `ADMIN_PASSWORD` from `backend/.env`.

### 4. Seed Demo Data (15+ customers, 20+ deals)
```bash
cd backend
python -m scripts.seed_demo_data
```

---

## Deployment

- **Backend (Render):** Blueprint provided in `render.yaml` (FastAPI + managed PostgreSQL; `backend/app/database.py` automatically normalizes `postgres://` / `postgresql://` URLs to `postgresql+psycopg://`).
- **Frontend (Vercel):** SPA rewrite configured in `frontend/vercel.json`. Set `VITE_API_BASE_URL` to your Render backend URL and add the Vercel origin to `CORS_ORIGINS` on Render.
