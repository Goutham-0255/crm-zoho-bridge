import type { CollectionRow } from '../api';

interface Props {
  rows: CollectionRow[];
}

const fmt = (val: string | number) =>
  Number(val || 0).toLocaleString('en-AE', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function CollectionsView({ rows }: Props) {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-4 py-3">
        <h2 className="text-sm font-semibold text-slate-900">Accounts Receivable Aging (AED)</h2>
        <p className="text-xs text-slate-500">Per-customer outstanding balance, aging buckets, and oldest unpaid invoice.</p>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wider text-slate-500">
            <tr>
              <th className="px-4 py-3">Customer</th>
              <th className="px-4 py-3 text-right">Outstanding</th>
              <th className="px-4 py-3 text-right">Current</th>
              <th className="px-4 py-3 text-right">1–30 Days</th>
              <th className="px-4 py-3 text-right">31–60 Days</th>
              <th className="px-4 py-3 text-right">61–90 Days</th>
              <th className="px-4 py-3 text-right">90+ Days</th>
              <th className="px-4 py-3">Oldest Unpaid Invoice</th>
              <th className="px-4 py-3">Deals</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 bg-white">
            {rows.length === 0 && (
              <tr>
                <td colSpan={9} className="px-4 py-10 text-center text-slate-500">
                  No open receivables found.
                </td>
              </tr>
            )}
            {rows.map((r) => (
              <tr key={r.customer_id} className="hover:bg-slate-50/70">
                <td className="px-4 py-3 font-medium text-slate-900">{r.customer_name}</td>
                <td className="px-4 py-3 text-right font-semibold tabular-nums text-slate-900">{fmt(r.outstanding_total)}</td>
                <td className="px-4 py-3 text-right tabular-nums text-slate-700">{fmt(r.current)}</td>
                <td className="px-4 py-3 text-right tabular-nums text-amber-700">{fmt(r.bucket_1_30)}</td>
                <td className="px-4 py-3 text-right tabular-nums text-orange-700">{fmt(r.bucket_31_60)}</td>
                <td className="px-4 py-3 text-right tabular-nums text-rose-700">{fmt(r.bucket_61_90)}</td>
                <td className="px-4 py-3 text-right font-medium tabular-nums text-rose-800">{fmt(r.bucket_90_plus)}</td>
                <td className="px-4 py-3 text-xs text-slate-700">
                  {r.oldest_unpaid_invoice_number ? (
                    <span>
                      <span className="font-mono font-medium">{r.oldest_unpaid_invoice_number}</span>
                      {r.oldest_unpaid_due_date && <span className="text-slate-500"> (due {r.oldest_unpaid_due_date})</span>}
                    </span>
                  ) : (
                    <span className="text-slate-400">—</span>
                  )}
                </td>
                <td className="px-4 py-3 text-xs font-mono text-slate-600">
                  {r.deal_ids.length ? r.deal_ids.join(', ') : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}