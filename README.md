# Bridge — Zoho CRM ↔ Zoho Books Integration

**Bridge** syncs deals and billing between **Zoho CRM** (Sales) and **Zoho Books** (Finance) using custom FastAPI + React code (no Zapier, Make, n8n, or Zoho Flow).

- **CRM → Books:** `Closed Won` deal → Customer match → Sales Order (5% VAT) → **50% / 30% / 20%** milestone invoices.
- **Books → CRM:** Invoice sent, payment recorded, overdue, or void → rolls back into Bridge & Zoho CRM (`Next_Step`).

---

## Architecture

```mermaid
flowchart LR
    CRM["Zoho CRM<br/>(Sales Deals)"]
    API["Bridge Backend<br/>(FastAPI + APScheduler)"]
    DB[("PostgreSQL / SQLite<br/>Sync State & Logs")]
    ZB["Zoho Books<br/>(SO, Invoices, Payments)"]
    UI["Bridge Dashboard<br/>(React UI)"]

    CRM -- "1. Closed Won (webhook / poll)" --> API
    API -- "2. Create Customer, SO, Invoices" --> ZB
    ZB -- "3. Invoice & Payment updates" --> API
    API -- "4. Update Next_Step (if changed)" --> CRM
    API <--> DB
    UI <-- "Basic Auth REST" --> API
```

### Why Zoho CRM Free Edition (and Workarounds)
- **CRM chosen:** Zoho CRM Free Edition (real CRM, no custom CRM built).
- **Line items:** Free Edition omits the Products module, so Bridge reads `/Deals/{id}/Products` first and falls back to `Description` lines formatted as `Item Name | Qty | Price`.
- **CRM rollups:** Free Edition allows 0 custom fields, so Bridge writes its summary into `Next_Step` (`<= 100` chars) only when the SHA-256 hash changes.

---

## How Sales Orders Become Invoices

1. **Money math (`Decimal`, `ROUND_HALF_UP`):** `AED 120,000 + 5% VAT = AED 126,000.00`.
2. **50 / 30 / 20 split:**
   - **M1 (50% on signing):** `63,000.00` — created automatically on `Closed Won`.
   - **M2 (30% at go-live):** `37,800.00` — created on demand (`+M2`).
   - **M3 (20% +90 days):** `25,200.00` — absorbs any `0.01` rounding penny so `M1 + M2 + M3 == SO Total` exactly.
3. **Traceability & idempotency:** Sales Orders carry `Reference# = CRM-{deal_id}` and Invoices carry `Reference# = CRM-{deal_id}-M1/M2/M3`. Bridge checks these references before every `POST`, so crashes or duplicate webhooks never create duplicates.

---

## Sequence Diagram (Closed Won → Paid)

```mermaid
sequenceDiagram
    actor Sales as Sales (Zoho CRM)
    participant Bridge as Bridge
    actor Finance as Finance (Zoho Books)

    Sales->>Bridge: Mark Deal "Closed Won"
    Bridge-->>Sales: 202 Accepted (non-blocking)
    Bridge->>Finance: Match or create Customer (pause if ambiguous)
    Bridge->>Finance: Map items strictly (never guess)
    Bridge->>Finance: Create Sales Order (CRM-{deal_id})
    Bridge->>Finance: Create Milestone 1 Invoice (50% Draft)

    Note over Bridge,Finance: Later, M2 (30%) & M3 (20%) raised via Bridge UI

    Finance->>Finance: Mark Invoice Sent & Record Payment
    Finance->>Bridge: Webhook / 5-min Sync (GET /invoices)
    Bridge->>Sales: Update Next_Step (only if values changed)
```

---

## Field Mapping

| Zoho CRM Field | Zoho Books Field | Owner | Direction |
| --- | --- | --- | --- |
| `Deal.id` | `SalesOrder.reference_number` (`CRM-{id}`) | Zoho CRM | CRM → Books |
| `Deal.Deal_Name` | `SalesOrder.notes` | Zoho CRM | CRM → Books |
| `Account.Account_Name`, `Email`, `Website` | `Contact.contact_name`, `email`, `website` | Zoho CRM | CRM → Books |
| `Deal.Amount` | `SalesOrder.total` (+5% VAT) | Zoho CRM | CRM → Books |
| `Deal.Description` (`Name \| Qty \| Price`) | `SalesOrder.line_items` | Zoho CRM | CRM → Books |
| `Deal.Next_Step` (SO#, Tot, Inv%, Pd%, Due, OD) | `SalesOrder` + `Invoices` + `Payments` | **Zoho Books** | **Books → CRM** |
| *(Dashboard Views)* | `Invoice.status`, `balance`, `due_date` | **Zoho Books** | **Books → UI** |

---

## API Call Accounting

Measured from `integration_logs` against live Zoho Books:

| Operation | Zoho Books API Calls | Notes |
| --- | --- | --- |
| **1 Deal: Closed Won → SO → M1** | **10 calls** | Customers, items, taxes, SO check/create, M1 check/create |
| **Raise M2 or M3** | **4 calls each** | Invoice ref check, taxes, SO read, create invoice |
| **Sync after payment** | **1 call** | `GET /invoices` (+ 1 CRM `PUT` only if hash changed) |
| **No-op sync (nothing changed)** | **1 call** | `GET /invoices?last_modified_time=...` (`0` CRM writes) |

*(1 `POST /oauth/v2/token` refresh runs at most once per hour and is cached in `oauth_tokens`.)*

---

## Section 5: Edge-Case Answers

1. **Zoho Books is unreachable for 6 hours on month-end. What happens?**
   - CRM never blocks (webhooks return `202` immediately).
   - Affected deals are marked `Retrying` (`FAILED_TRANSIENT`) with exponential backoff.
   - Once Zoho Books recovers, APScheduler drains all queued deals automatically with zero duplicates (`CRM-{id}` lookup).

2. **Deal is reopened after the first invoice was sent. What should happen?**
   - Never auto-void or delete a sent legal/tax invoice.
   - Keep the Sales Order and M1 intact, block M2/M3 creation while the deal isn't `Closed Won`, and alert Finance/Sales to handle any cancellation manually.

3. **Deal amount changes after the Sales Order exists, before the second invoice.**
   - Do not overwrite M1 or blindly recreate the Sales Order.
   - Compare CRM `Amount` vs `DealSync.net_amount`, freeze automatic M2/M3 creation, and flag the deal for Finance to adjust the Sales Order or remaining milestones.

4. **CRM sends the same Closed Won event 3 times, out of order with an earlier stage change.**
   - `ProcessedEvent` drops duplicate `event_id`s.
   - Bridge always re-fetches the live deal stage from Zoho CRM (never trusts stale webhook snapshots).
   - `DealSync.crm_deal_id` (`UNIQUE`) and `CRM-{id}` reference checks guarantee at-most-once creation.

5. **An invoice is voided in Zoho Books and re-issued under a new number.**
   - `void` / `deleted` invoices are excluded from `% Invoiced`, `Unpaid`, and `Collections Aging`.
   - Next sync marks the old milestone `void` and binds the newly issued invoice's ID/number without double-counting.

6. **One payment is recorded against two invoices from two different deals.**
   - Zoho Books updates `balance` and `status` on each individual invoice.
   - Bridge syncs `/invoices` (not payment headers), so both deals update independently with their exact applied amounts.

7. **Zoho Books daily API limit is reached in the afternoon. What does Finance see?**
   - Bridge throttles requests (`650 ms` gap) and retries `429` with `Retry-After`.
   - Finance sees every `429` in **Logs**, sees pending deals marked **`Retrying`** in **Deals**, and can still view all synced deals and **Collections Aging** from the local database.

---

## Setup & Running Locally

### Backend
```bash
cd backend
python -m venv .venv
.venv/Scripts/activate      # or source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # add ZOHO_* keys & ADMIN_PASSWORD
uvicorn app.main:app --reload --port 8000
```

### Tests
```bash
cd backend
pytest tests -v
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` and sign in with `ADMIN_USERNAME` / `ADMIN_PASSWORD`.

### Seed Demo Data (15+ Customers, 20+ Deals)
```bash
cd backend
python -m scripts.seed_demo_data
```

## Deployment
- **Backend:** Render Blueprint in [render.yaml](render.yaml) (FastAPI + PostgreSQL).
- **Frontend:** Vercel config in [frontend/vercel.json](frontend/vercel.json) (set `VITE_API_BASE_URL` to Render URL and update `CORS_ORIGINS` on Render).
