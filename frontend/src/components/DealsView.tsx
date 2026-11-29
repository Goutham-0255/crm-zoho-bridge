import { Fragment, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ChevronRight,
  Plus,
  RefreshCw,
  Search,
} from 'lucide-react';
import type { ApiMetrics, DealSyncItem } from '../api';
import { StatusBadge } from './StatusBadge';

interface Props {
  deals: DealSyncItem[];
  metrics: ApiMetrics | null;
  busyId: string | null;
  onRetrySync: (dealId: string) => void;
  onRaiseMilestone: (dealId: string, milestoneNumber: number) => void;
  onOpenReviews: () => void;
}

type StatusFilter = 'all' | 'attention' | 'overdue' | 'completed';

const ATTENTION_STATUSES = new Set([
  'AWAITING_CUSTOMER_REVIEW',
  'UNMAPPED_ITEMS',
  'FAILED_PERMANENT',
  'FAILED_TRANSIENT',
]);

const fmt = (val: string | number | null | undefined) =>
  Number(val || 0).toLocaleString('en-AE', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

const DOT_COLOR: Record<string, string> = {
  paid: 'bg-emerald-500',
  sent: 'bg-sky-500',
  partially_paid: 'bg-amber-500',
  overdue: 'bg-red-500',
  void: 'bg-zinc-300',
  draft: 'bg-zinc-400',
};

export function DealsView({
  deals,
  metrics,
  busyId,
  onRetrySync,
  onRaiseMilestone,
  onOpenReviews,
}: Props) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState<StatusFilter>('all');
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const summary = useMemo(() => {
    let totalSO = 0;
    let totalUnpaid = 0;
    let totalNotInvoiced = 0;
    let attention = 0;
    let overdue = 0;

    for (const d of deals) {
      const so = Number(d.sales_order_total || 0);
      const unpaid = Number(d.amount_invoiced_unpaid || 0);
      const notInv = Number(d.amount_not_yet_invoiced || 0);
      totalSO += so;
      totalUnpaid += unpaid;
      totalNotInvoiced += notInv;
      if (ATTENTION_STATUSES.has(d.sync_status)) attention += 1;
      if (d.is_overdue) overdue += 1;
    }

    const totalInvoiced = Math.max(0, totalSO - totalNotInvoiced);
    const totalCollected = Math.max(0, totalInvoiced - totalUnpaid);
    const pctCollected = totalSO > 0 ? Math.round((totalCollected / totalSO) * 100) : 0;

    return {
      totalSO,
      totalCollected,
      totalUnpaid,
      pctCollected,
      attention,
      overdue,
      booksCalls: metrics?.total_zoho_calls ?? 0,
      crmCalls: metrics?.total_crm_calls ?? metrics?.total_hubspot_calls ?? 0,
    };
  }, [deals, metrics]);

  const filteredDeals = useMemo(() => {
    const q = query.trim().toLowerCase();
    return deals.filter((d) => {
      if (filter === 'attention' && !ATTENTION_STATUSES.has(d.sync_status)) return false;
      if (filter === 'overdue' && !d.is_overdue) return false;
      if (filter === 'completed' && d.sync_status !== 'COMPLETED') return false;
      if (!q) return true;
      return (
        d.deal_name.toLowerCase().includes(q) ||
        d.crm_company_name.toLowerCase().includes(q) ||
        (d.zoho_customer_name ?? '').toLowerCase().includes(q) ||
        (d.zoho_sales_order_number ?? '').toLowerCase().includes(q) ||
        d.crm_deal_id.toLowerCase().includes(q)
      );
    });
  }, [deals, query, filter]);

  return (
    <div className="space-y-4">
      {/* Unified 4-segment KPI strip */}
      <div className="grid grid-cols-2 divide-y divide-zinc-200 overflow-hidden rounded-lg border border-zinc-200 bg-white lg:grid-cols-4 lg:divide-x lg:divide-y-0">
        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            Contract Value
          </div>
          <div className="mt-1 flex items-baseline gap-1.5">
            <span className="text-lg font-semibold tabular-nums text-zinc-900">
              AED {fmt(summary.totalSO)}
            </span>
          </div>
          <div className="mt-0.5 text-[12px] text-zinc-500">
            {deals.length} {deals.length === 1 ? 'deal' : 'deals'} tracked
          </div>
        </div>

        <div className="px-4 py-3">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
              Collected
            </span>
            <span className="text-[11px] font-medium tabular-nums text-emerald-700">
              {summary.pctCollected}%
            </span>
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums text-zinc-900">
            AED {fmt(summary.totalCollected)}
          </div>
          <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-zinc-100">
            <div
              className="h-full rounded-full bg-emerald-600 transition-all"
              style={{ width: `${Math.min(100, summary.pctCollected)}%` }}
            />
          </div>
        </div>

        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            Attention
          </div>
          <div className="mt-1 flex items-baseline gap-2">
            <span
              className={`text-lg font-semibold tabular-nums ${
                summary.attention > 0 ? 'text-amber-600' : 'text-zinc-900'
              }`}
            >
              {summary.attention}
            </span>
            <span className="text-[12px] text-zinc-500">blocked</span>
          </div>
          <div className="mt-0.5 text-[12px] text-zinc-500">
            {summary.overdue > 0 ? (
              <span className="font-medium text-red-600">{summary.overdue} overdue</span>
            ) : (
              '0 overdue'
            )}
          </div>
        </div>

        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            API Telemetry
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums text-zinc-900">
            {summary.booksCalls + summary.crmCalls}
          </div>
          <div className="mt-0.5 text-[12px] tabular-nums text-zinc-500">
            {summary.booksCalls} Books · {summary.crmCalls} CRM
          </div>
        </div>
      </div>

      {/* Filter Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-zinc-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search deal, customer, or SO #..."
            className="w-full rounded-md border border-zinc-200 bg-white py-1.5 pl-8 pr-3 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
          />
        </div>

        <div className="inline-flex rounded-md border border-zinc-200 bg-white p-0.5 text-[12px]">
          {(
            [
              ['all', 'All'],
              ['attention', 'Attention'],
              ['overdue', 'Overdue'],
              ['completed', 'Completed'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              className={`rounded px-2.5 py-1 font-medium transition ${
                filter === key
                  ? 'bg-zinc-900 text-white'
                  : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {/* Deals Table */}
      <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white">
        <div className="overflow-x-auto">
          <table className="min-w-full text-[13px]">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50/70 text-left text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                <th className="w-7 px-2 py-2.5"></th>
                <th className="px-3 py-2.5">Deal / Customer</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5 text-right">SO Total</th>
                <th className="px-3 py-2.5 text-right">Invoiced</th>
                <th className="px-3 py-2.5 text-right">Collected</th>
                <th className="px-3 py-2.5 text-right">Unpaid</th>
                <th className="px-3 py-2.5">Milestones (50 / 30 / 20)</th>
                <th className="w-12 px-3 py-2.5"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {filteredDeals.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-zinc-400">
                    {deals.length === 0
                      ? 'No deals synced yet. Click Sync to fetch Closed Won deals from Zoho CRM.'
                      : 'No deals match your current filter.'}
                  </td>
                </tr>
              )}
              {filteredDeals.map((d) => {
                const isOpen = expandedId === d.id;
                return (
                  <Fragment key={d.id}>
                    <tr
                      onClick={() => setExpandedId(isOpen ? null : d.id)}
                      className="cursor-pointer transition-colors hover:bg-zinc-50/80"
                    >
                      <td className="px-2 py-2.5 text-zinc-400">
                        <ChevronRight
                          className={`h-3.5 w-3.5 transition-transform ${
                            isOpen ? 'rotate-90 text-zinc-700' : ''
                          }`}
                        />
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-zinc-900 leading-snug">
                          {d.deal_name}
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-zinc-500">
                          <span>{d.zoho_customer_name ?? d.crm_company_name}</span>
                          {d.zoho_sales_order_number && (
                            <>
                              <span className="text-zinc-300">·</span>
                              <span className="font-mono text-zinc-600">
                                {d.zoho_sales_order_number}
                              </span>
                            </>
                          )}
                        </div>
                        {d.last_error && (
                          <div className="mt-1 flex items-center gap-1 text-[11px] text-red-600">
                            <AlertTriangle className="h-3 w-3 shrink-0" />
                            <span className="line-clamp-1">{d.last_error}</span>
                          </div>
                        )}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <div className="flex flex-col items-start gap-1">
                          <StatusBadge status={d.sync_status} />
                          {d.is_overdue && <StatusBadge status="overdue" />}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-right font-medium tabular-nums text-zinc-900 whitespace-nowrap">
                        {fmt(d.sales_order_total)}
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-zinc-600">
                        {d.percentage_invoiced}%
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-emerald-700 font-medium">
                        {d.percentage_collected}%
                      </td>
                      <td className="px-3 py-2.5 text-right tabular-nums text-zinc-900 whitespace-nowrap">
                        {fmt(d.amount_invoiced_unpaid)}
                      </td>
                      <td
                        className="px-3 py-2.5"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="flex flex-wrap items-center gap-1">
                          {d.milestones.map((m) =>
                            m.zoho_invoice_id ? (
                              <span
                                key={m.milestone_number}
                                className="inline-flex items-center gap-1.5 rounded border border-zinc-200 bg-zinc-50 px-1.5 py-0.5 text-[11px]"
                                title={`${m.invoice_number ?? ''} · ${m.status} · AED ${fmt(m.total_amount)}`}
                              >
                                <span
                                  className={`h-1.5 w-1.5 rounded-full ${
                                    DOT_COLOR[m.status] ?? 'bg-zinc-400'
                                  }`}
                                />
                                <span className="font-medium text-zinc-700">
                                  M{m.milestone_number}
                                </span>
                                <span className="font-mono text-[10px] text-zinc-400">
                                  {m.status}
                                </span>
                              </span>
                            ) : (
                              <button
                                key={m.milestone_number}
                                disabled={
                                  !d.zoho_sales_order_id ||
                                  busyId === `${d.crm_deal_id}-m${m.milestone_number}`
                                }
                                onClick={() =>
                                  onRaiseMilestone(d.crm_deal_id, m.milestone_number)
                                }
                                className="inline-flex items-center gap-0.5 rounded border border-zinc-300 bg-white px-1.5 py-0.5 text-[11px] font-medium text-zinc-700 hover:bg-zinc-50 disabled:cursor-not-allowed disabled:opacity-35"
                              >
                                <Plus className="h-2.5 w-2.5" />
                                M{m.milestone_number}
                              </button>
                            )
                          )}
                        </div>
                      </td>
                      <td
                        className="px-3 py-2.5 text-right"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          disabled={busyId === d.crm_deal_id}
                          onClick={() => onRetrySync(d.crm_deal_id)}
                          className="inline-flex items-center justify-center rounded border border-zinc-200 bg-white p-1.5 text-zinc-500 transition hover:border-zinc-300 hover:text-zinc-900 disabled:opacity-35"
                          title="Re-sync deal"
                        >
                          <RefreshCw
                            className={`h-3.5 w-3.5 ${
                              busyId === d.crm_deal_id ? 'animate-spin' : ''
                            }`}
                          />
                        </button>
                      </td>
                    </tr>

                    {isOpen && (
                      <tr className="bg-zinc-50/60">
                        <td colSpan={9} className="px-5 py-4">
                          <div className="space-y-3">
                            {d.last_error && (
                              <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-red-200 bg-red-50/70 px-3 py-2 text-[12px] text-red-800">
                                <div className="flex items-start gap-2">
                                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-600" />
                                  <span>{d.last_error}</span>
                                </div>
                                {(d.sync_status === 'AWAITING_CUSTOMER_REVIEW' ||
                                  d.sync_status === 'UNMAPPED_ITEMS') && (
                                  <button
                                    onClick={onOpenReviews}
                                    className="rounded border border-red-300 bg-white px-2 py-0.5 text-[11px] font-medium text-red-700 hover:bg-red-50"
                                  >
                                    Resolve in Reviews
                                  </button>
                                )}
                              </div>
                            )}

                            {/* Metadata Strip */}
                            <div className="grid grid-cols-2 gap-3 rounded-md border border-zinc-200 bg-white px-3 py-2 text-[12px] sm:grid-cols-5">
                              <div>
                                <div className="text-[10px] uppercase tracking-wider text-zinc-400">
                                  CRM Deal ID
                                </div>
                                <div className="mt-0.5 font-mono text-zinc-700">
                                  {d.crm_deal_id}
                                </div>
                              </div>
                              <div>
                                <div className="text-[10px] uppercase tracking-wider text-zinc-400">
                                  Zoho Customer ID
                                </div>
                                <div className="mt-0.5 font-mono text-zinc-700">
                                  {d.zoho_customer_id ?? '—'}
                                </div>
                              </div>
                              <div>
                                <div className="text-[10px] uppercase tracking-wider text-zinc-400">
                                  Net Amount
                                </div>
                                <div className="mt-0.5 font-medium tabular-nums text-zinc-900">
                                  {d.currency} {fmt(d.net_amount)}
                                </div>
                              </div>
                              <div>
                                <div className="text-[10px] uppercase tracking-wider text-zinc-400">
                                  Not Yet Invoiced
                                </div>
                                <div className="mt-0.5 font-medium tabular-nums text-zinc-900">
                                  {d.currency} {fmt(d.amount_not_yet_invoiced)}
                                </div>
                              </div>
                              <div>
                                <div className="text-[10px] uppercase tracking-wider text-zinc-400">
                                  Next Due Date
                                </div>
                                <div className="mt-0.5 tabular-nums text-zinc-700">
                                  {d.next_due_date ?? '—'}
                                </div>
                              </div>
                            </div>

                            {/* Milestone Cards */}
                            <div className="grid gap-2.5 sm:grid-cols-3">
                              {d.milestones.map((m) => (
                                <div
                                  key={m.milestone_number}
                                  className="flex flex-col justify-between rounded-md border border-zinc-200 bg-white p-3"
                                >
                                  <div className="flex items-start justify-between gap-2">
                                    <div>
                                      <div className="text-[12px] font-semibold text-zinc-900">
                                        Milestone {m.milestone_number} ({m.percentage}%)
                                      </div>
                                      <div className="text-[11px] text-zinc-500">
                                        {m.label}
                                      </div>
                                    </div>
                                    <StatusBadge status={m.status} />
                                  </div>

                                  <div className="mt-3 flex items-end justify-between border-t border-zinc-100 pt-2 text-[12px]">
                                    <div>
                                      <div className="font-mono text-[11px] text-zinc-500">
                                        {m.invoice_number ?? 'Not raised'}
                                      </div>
                                      {m.due_date && (
                                        <div className="text-[11px] text-zinc-400">
                                          Due {m.due_date}
                                        </div>
                                      )}
                                    </div>
                                    <div className="text-right">
                                      <div className="font-semibold tabular-nums text-zinc-900">
                                        {d.currency} {fmt(m.total_amount)}
                                      </div>
                                      {m.zoho_invoice_id && m.balance != null ? (
                                        <div className="text-[11px] tabular-nums text-zinc-500">
                                          Bal: {fmt(m.balance)}
                                        </div>
                                      ) : (
                                        <button
                                          disabled={
                                            !d.zoho_sales_order_id ||
                                            busyId ===
                                              `${d.crm_deal_id}-m${m.milestone_number}`
                                          }
                                          onClick={() =>
                                            onRaiseMilestone(
                                              d.crm_deal_id,
                                              m.milestone_number
                                            )
                                          }
                                          className="mt-1 rounded bg-zinc-900 px-2 py-0.5 text-[11px] font-medium text-white hover:bg-zinc-800 disabled:opacity-35"
                                        >
                                          Raise Invoice
                                        </button>
                                      )}
                                    </div>
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
