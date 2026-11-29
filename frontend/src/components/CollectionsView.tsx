import { useMemo } from 'react';
import type { CollectionRow } from '../api';

interface Props {
  rows: CollectionRow[];
}

const fmt = (val: string | number) =>
  Number(val || 0).toLocaleString('en-AE', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

function BucketCell({ value, tone }: { value: string; tone: 'amber' | 'orange' | 'red' }) {
  const num = Number(value || 0);
  if (num <= 0) {
    return (
      <td className="px-3 py-2.5 text-right tabular-nums text-zinc-300">
        {fmt(value)}
      </td>
    );
  }
  const color =
    tone === 'amber'
      ? 'text-amber-700 font-medium'
      : tone === 'orange'
        ? 'text-orange-700 font-medium'
        : 'text-red-700 font-semibold';
  return (
    <td className={`px-3 py-2.5 text-right tabular-nums ${color}`}>
      {fmt(value)}
    </td>
  );
}

export function CollectionsView({ rows }: Props) {
  const totals = useMemo(() => {
    let outstanding = 0;
    let current = 0;
    let overdue = 0;
    for (const r of rows) {
      outstanding += Number(r.outstanding_total || 0);
      current += Number(r.current || 0);
      overdue +=
        Number(r.bucket_1_30 || 0) +
        Number(r.bucket_31_60 || 0) +
        Number(r.bucket_61_90 || 0) +
        Number(r.bucket_90_plus || 0);
    }
    return { outstanding, current, overdue };
  }, [rows]);

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 divide-x divide-zinc-200 overflow-hidden rounded-lg border border-zinc-200 bg-white">
        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            Total Receivable
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums text-zinc-900">
            AED {fmt(totals.outstanding)}
          </div>
        </div>
        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            Current
          </div>
          <div className="mt-1 text-lg font-semibold tabular-nums text-zinc-900">
            AED {fmt(totals.current)}
          </div>
        </div>
        <div className="px-4 py-3">
          <div className="text-[11px] font-medium uppercase tracking-wider text-zinc-400">
            Overdue
          </div>
          <div
            className={`mt-1 text-lg font-semibold tabular-nums ${
              totals.overdue > 0 ? 'text-red-600' : 'text-zinc-900'
            }`}
          >
            AED {fmt(totals.overdue)}
          </div>
        </div>
      </div>

      <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white">
        <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-2.5">
          <div>
            <h2 className="text-[13px] font-semibold text-zinc-900">
              Accounts Receivable Aging (AED)
            </h2>
          </div>
          <span className="text-[12px] text-zinc-400">
            {rows.length} {rows.length === 1 ? 'customer' : 'customers'}
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="min-w-full text-[13px]">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50/70 text-left text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                <th className="px-3 py-2.5">Customer</th>
                <th className="px-3 py-2.5 text-right">Outstanding</th>
                <th className="px-3 py-2.5 text-right">Current</th>
                <th className="px-3 py-2.5 text-right">1–30d</th>
                <th className="px-3 py-2.5 text-right">31–60d</th>
                <th className="px-3 py-2.5 text-right">61–90d</th>
                <th className="px-3 py-2.5 text-right">90+d</th>
                <th className="px-3 py-2.5">Oldest Unpaid</th>
                <th className="px-3 py-2.5">Deals</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {rows.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-4 py-10 text-center text-zinc-400">
                    No open receivables.
                  </td>
                </tr>
              )}
              {rows.map((r) => (
                <tr key={r.customer_id} className="hover:bg-zinc-50/70">
                  <td className="px-3 py-2.5 font-medium text-zinc-900">
                    {r.customer_name}
                  </td>
                  <td className="px-3 py-2.5 text-right font-semibold tabular-nums text-zinc-900">
                    {fmt(r.outstanding_total)}
                  </td>
                  <td className="px-3 py-2.5 text-right tabular-nums text-zinc-600">
                    {fmt(r.current)}
                  </td>
                  <BucketCell value={r.bucket_1_30} tone="amber" />
                  <BucketCell value={r.bucket_31_60} tone="orange" />
                  <BucketCell value={r.bucket_61_90} tone="red" />
                  <BucketCell value={r.bucket_90_plus} tone="red" />
                  <td className="px-3 py-2.5 text-[12px] text-zinc-600">
                    {r.oldest_unpaid_invoice_number ? (
                      <>
                        <span className="font-mono text-zinc-800">
                          {r.oldest_unpaid_invoice_number}
                        </span>
                        {r.oldest_unpaid_due_date && (
                          <span className="text-zinc-400">
                            {' '}
                            · due {r.oldest_unpaid_due_date}
                          </span>
                        )}
                      </>
                    ) : (
                      <span className="text-zinc-300">—</span>
                    )}
                  </td>
                  <td className="px-3 py-2.5 text-[12px] font-mono text-zinc-500">
                    {r.deal_ids.length ? r.deal_ids.join(', ') : '—'}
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
