const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '';

export interface Milestone {
  milestone_number: number;
  label: string;
  percentage: string;
  total_amount: string;
  zoho_invoice_id: string | null;
  invoice_number: string | null;
  status: string;
  balance: string | null;
  due_date: string | null;
}

export interface DealSyncItem {
  id: number;
  crm_deal_id: string;
  deal_name: string;
  crm_company_name: string;
  currency: string;
  net_amount: string;
  sales_order_total: string;
  zoho_customer_id: string | null;
  zoho_customer_name: string | null;
  zoho_sales_order_id: string | null;
  zoho_sales_order_number: string | null;
  sync_status: string;
  last_error: string | null;
  retry_count: number;
  percentage_invoiced: string;
  percentage_collected: string;
  amount_invoiced_unpaid: string;
  amount_not_yet_invoiced: string;
  next_due_date: string | null;
  is_overdue: boolean;
  milestones: Milestone[];
}

export interface CollectionRow {
  customer_id: string;
  customer_name: string;
  outstanding_total: string;
  current: string;
  bucket_1_30: string;
  bucket_31_60: string;
  bucket_61_90: string;
  bucket_90_plus: string;
  oldest_unpaid_invoice_number: string | null;
  oldest_unpaid_due_date: string | null;
  deal_ids: string[];
}

export interface IntegrationLogRow {
  id: number;
  crm_deal_id: string | null;
  system: 'ZOHO' | 'ZOHO_CRM' | 'HUBSPOT';
  direction: 'OUTBOUND' | 'INBOUND';
  method: string;
  endpoint: string;
  status_code: number | null;
  duration_ms: number | null;
  sync_run_id: string | null;
  request_summary: string | null;
  response_summary: string | null;
  error_message: string | null;
  created_at: string;
}

export interface CustomerCandidate {
  contact_id: string;
  contact_name: string;
  email: string | null;
  website: string | null;
  tax_number: string | null;
}

export interface ReviewItem {
  id: number;
  crm_deal_id: string;
  deal_name: string;
  crm_company_name: string;
  candidates: CustomerCandidate[];
  created_at: string;
}

export interface ItemMappingRow {
  id: number;
  crm_product_id: string;
  crm_sku: string | null;
  crm_name: string;
  zoho_item_id: string;
  zoho_item_name: string | null;
  created_at: string;
}

export interface ZohoItemOption {
  item_id: string;
  name: string;
  sku: string | null;
  rate: number | null;
}

export interface ApiMetrics {
  total_zoho_calls: number;
  total_crm_calls?: number;
  total_hubspot_calls: number;
  zoho_calls_per_deal: { crm_deal_id: string; calls: number }[];
}

export interface SyncRunResult {
  crm_to_zoho?: { closed_won_checked: number; new_deals_synced: number };
  zoho_to_crm: { invoices_checked: number; deals_affected: number; crm_deals_updated: number };
}

export function getAuthHeader(): string | null {
  return sessionStorage.getItem('bridge_auth');
}

export function setAuthCredentials(username: string, password: string): void {
  const token = btoa(`${username}:${password}`);
  sessionStorage.setItem('bridge_auth', `Basic ${token}`);
}

export function clearAuthCredentials(): void {
  sessionStorage.removeItem('bridge_auth');
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const auth = getAuthHeader();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(auth ? { Authorization: auth } : {}),
      ...(init?.headers ?? {}),
    },
  });

  if (res.status === 401) {
    clearAuthCredentials();
    throw new Error('UNAUTHORIZED');
  }
  if (!res.ok) {
    const text = await res.text();
    let detail = text;
    try {
      const parsed = JSON.parse(text);
      if (parsed?.detail) detail = String(parsed.detail);
    } catch {
      // keep raw text
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  const contentType = res.headers.get('content-type') ?? '';
  if (!contentType.includes('application/json')) {
    throw new Error(
      `Expected JSON from API (${API_BASE || 'same-origin'}) — check VITE_API_BASE_URL in Vercel`
    );
  }
  return res.json() as Promise<T>;
}

export const api = {
  checkAuth: () => apiFetch<{ username: string }>('/api/auth/me'),
  getDeals: () => apiFetch<DealSyncItem[]>('/api/deals'),
  syncDeal: (dealId: string) =>
    apiFetch<{ crm_deal_id: string; sync_status: string; last_error?: string | null }>(
      `/api/deals/${dealId}/sync`,
      { method: 'POST' },
    ),
  raiseMilestone: (dealId: string, milestoneNumber: number) =>
    apiFetch<{ milestone_number: number; zoho_invoice_id: string; status: string }>(
      `/api/deals/${dealId}/milestones/${milestoneNumber}`,
      { method: 'POST' },
    ),
  getCollections: () => apiFetch<CollectionRow[]>('/api/collections'),
  getLogs: (dealId?: string, system?: string) => {
    const params = new URLSearchParams();
    if (dealId) params.set('crm_deal_id', dealId);
    if (system) params.set('system', system);
    const qs = params.toString();
    return apiFetch<IntegrationLogRow[]>(`/api/logs${qs ? `?${qs}` : ''}`);
  },
  getReviews: () => apiFetch<ReviewItem[]>('/api/reviews'),
  resolveReview: (reviewId: number, selectedId: string, selectedName?: string) =>
    apiFetch(`/api/reviews/${reviewId}/resolve`, {
      method: 'POST',
      body: JSON.stringify({
        selected_zoho_customer_id: selectedId,
        selected_zoho_customer_name: selectedName ?? null,
      }),
    }),
  getItemMappings: () => apiFetch<ItemMappingRow[]>('/api/item-mappings'),
  saveItemMapping: (body: {
    crm_product_id: string;
    crm_name: string;
    zoho_item_id: string;
    crm_sku?: string;
    zoho_item_name?: string;
  }) => apiFetch('/api/item-mappings', { method: 'POST', body: JSON.stringify(body) }),
  deleteItemMapping: (mappingId: number) =>
    apiFetch(`/api/item-mappings/${mappingId}`, { method: 'DELETE' }),
  getZohoItems: () => apiFetch<ZohoItemOption[]>('/api/zoho/items'),
  getMetrics: () => apiFetch<ApiMetrics>('/api/metrics/api-calls'),
  runSync: () => apiFetch<SyncRunResult>('/api/sync/run', { method: 'POST' }),
};
