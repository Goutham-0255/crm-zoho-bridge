import { AlertTriangle, RefreshCw, Receipt } from 'lucide-react';
import type { ApiMetrics, DealSyncItem } from '../api';
import { StatusBadge } from './StatusBadge';

interface Props {
  deals: DealSyncItem[];
  metrics: ApiMetrics | null;
  busyId: string | null;
  onRetrySync: (dealId: string) => void;
  onRaiseMilestone: (dealId: string, milestoneNumber: number) => void;
}

const fmt = (val: string | number) =>
  Number(val || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function DealsView({ deals, metrics, busyId, onRetrySync, onRaiseMilestone }: Props) {
  return (
    <div className="space-y-6">
      {/* KPI / API Call Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Synced Deals</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{deals.length}</div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Needs Attention</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-amber-600">
            {deals.filter((d) => ['AWAITING_CUSTOMER_REVIEW', 'UNMAPPED_ITEMS', 'FAILED_PERMANENT', 'FAILED_TRANSIENT'].includes(d.sync_status)).length}
          </div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">Zoho API Calls</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{metrics?.total_zoho_calls ?? 0}</div>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <div className="text-xs font-medium text-slate-500">HubSpot API Calls</div>
          <div className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">{metrics?.total_hubspot_calls ?? 0}</div>
        </div>
      </div>

      {/* Deals Table */}
      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-sm">
            <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Deal / Customer</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">SO Total (AED)</th>
                <th className="px-4 py-3 text-right">Invoiced</th>
                <th className="px-4 py-3 text-right">Collected</th>
                <th className="px-4 py-3 text-right">Unpaid</th>
                <th className="px-4 py-3">Milestones (50 / 30 / 20)</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 bg-white">
              {deals.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-slate-500">
                    No deals synced yet. Trigger a HubSpot Closed Won webhook or run sync.
                  </td>
                </tr>
              )}
              {deals.map((d) => (
                <tr key={d.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3">
                    <div className="font-medium text-slate-900">{d.deal_name}</div>
                    <div className="text-xs text-slate-500">
                      {d.zoho_customer_name ?? d.crm_company_name} · Deal #{d.crm_deal_id}
                    </div>
                    {d.zoho_sales_order_number && (
                      <div className="mt-0.5 text-xs font-mono text-slate-500">
                        SO: {d.zoho_sales_order_number}
                      </div>
                    )}
                    {d.last_error && (
                      <div className="mt-1 flex items-center gap-1 text-xs text-rose-600">
                        <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                        <span className="line-clamp-1">{d.last_error}</span>
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={d.sync_status} />
                    {d.is_overdue && (
                      <div className="mt-1">
                        <StatusBadge status="overdue" />
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right font-medium tabular-nums text-slate-900">
                    {fmt(d.sales_order_total)}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-700">{d.percentage_invoiced}%</td>
                  <td className="px-4 py-3 text-right tabular-nums text-emerald-700">{d.percentage_collected}%</td>
                  <td className="px-4 py-3 text-right tabular-nums text-slate-900">{fmt(d.amount_invoiced_unpaid)}</td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap gap-1.5">
                      {d.milestones.map((m) =>
                        m.zoho_invoice_id ? (
                          <span
                            key={m.milestone_number}
                            className="inline-flex items-center gap-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs"
                            title={`${m.invoice_number ?? ''} (${m.status})`}
                          >
                            <Receipt className="h-3 w-3 text-slate-400" />
                            M{m.milestone_number}: <StatusBadge status={m.status} />
                          </span>
                        ) : (
                          <button
                            key={m.milestone_number}
                            disabled={!d.zoho_sales_order_id || busyId === `${d.crm_deal_id}-m${m.milestone_number}`}
                            onClick={() => onRaiseMilestone(d.crm_deal_id, m.milestone_number)}
                            className="rounded border border-slate-300 bg-white px-2 py-0.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                          >
                            + Raise M{m.milestone_number} ({m.percentage}%)
                          </button>
                        )
                      )}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      disabled={busyId === d.crm_deal_id}
                      onClick={() => onRetrySync(d.crm_deal_id)}
                      className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      <RefreshCw className={`h-3.5 w-3.5 ${busyId === d.crm_deal_id ? 'animate-spin' : ''}`} />
                      Retry
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}