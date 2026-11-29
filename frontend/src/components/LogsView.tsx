import { Fragment, useMemo, useState } from 'react';
import { ChevronRight } from 'lucide-react';
import type { IntegrationLogRow } from '../api';

interface Props {
  logs: IntegrationLogRow[];
  dealFilter: string;
  systemFilter: string;
  onFilterChange: (dealId: string, system: string) => void;
}

function formatPayload(raw: string | null): string {
  if (!raw) return '—';
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
}

const METHOD_STYLE: Record<string, string> = {
  GET: 'text-zinc-600 bg-zinc-100',
  POST: 'text-sky-700 bg-sky-50',
  PUT: 'text-amber-700 bg-amber-50',
  DELETE: 'text-red-700 bg-red-50',
};

export function LogsView({ logs, dealFilter, systemFilter, onFilterChange }: Props) {
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [errorsOnly, setErrorsOnly] = useState(false);

  const visibleLogs = useMemo(() => {
    if (!errorsOnly) return logs;
    return logs.filter(
      (l) => (l.status_code ?? 200) >= 400 || Boolean(l.error_message)
    );
  }, [logs, errorsOnly]);

  return (
    <div className="space-y-3">
      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="text"
          value={dealFilter}
          onChange={(e) => onFilterChange(e.target.value, systemFilter)}
          placeholder="Filter by Deal ID…"
          className="w-56 rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
        />
        <select
          value={systemFilter}
          onChange={(e) => onFilterChange(dealFilter, e.target.value)}
          className="rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[13px] text-zinc-700 focus:border-zinc-900 focus:outline-none"
        >
          <option value="">All Systems</option>
          <option value="ZOHO">Zoho Books</option>
          <option value="ZOHO_CRM">Zoho CRM</option>
        </select>
        <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[12px] text-zinc-600 select-none">
          <input
            type="checkbox"
            checked={errorsOnly}
            onChange={(e) => setErrorsOnly(e.target.checked)}
            className="h-3.5 w-3.5 rounded border-zinc-300 accent-zinc-900"
          />
          Errors only
        </label>
        <span className="ml-auto text-[12px] tabular-nums text-zinc-400">
          {visibleLogs.length} calls
        </span>
      </div>

      {/* Logs Table */}
      <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white">
        <div className="overflow-x-auto">
          <table className="min-w-full text-[13px]">
            <thead>
              <tr className="border-b border-zinc-200 bg-zinc-50/70 text-left text-[11px] font-medium uppercase tracking-wider text-zinc-500">
                <th className="w-6 px-2 py-2.5"></th>
                <th className="px-3 py-2.5">Time</th>
                <th className="px-3 py-2.5">Deal</th>
                <th className="px-3 py-2.5">System</th>
                <th className="px-3 py-2.5">Request</th>
                <th className="px-3 py-2.5 text-right">Status</th>
                <th className="px-3 py-2.5 text-right">Latency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100">
              {visibleLogs.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-zinc-400">
                    No API calls match the current filter.
                  </td>
                </tr>
              )}
              {visibleLogs.map((log) => {
                const isOpen = expandedId === log.id;
                const isErr =
                  (log.status_code ?? 200) >= 400 || Boolean(log.error_message);
                const methodCls =
                  METHOD_STYLE[log.method.toUpperCase()] ??
                  'text-zinc-600 bg-zinc-100';
                return (
                  <Fragment key={log.id}>
                    <tr
                      onClick={() => setExpandedId(isOpen ? null : log.id)}
                      className="cursor-pointer transition-colors hover:bg-zinc-50/70"
                    >
                      <td className="px-2 py-2 text-zinc-300">
                        <ChevronRight
                          className={`h-3.5 w-3.5 transition-transform ${
                            isOpen ? 'rotate-90 text-zinc-700' : ''
                          }`}
                        />
                      </td>
                      <td className="px-3 py-2 text-[12px] tabular-nums text-zinc-500 whitespace-nowrap">
                        {new Date(log.created_at).toLocaleString()}
                      </td>
                      <td className="px-3 py-2 font-mono text-[12px] text-zinc-500">
                        {log.crm_deal_id ?? '—'}
                      </td>
                      <td className="px-3 py-2 text-[12px] text-zinc-600 whitespace-nowrap">
                        {log.system === 'ZOHO_CRM' ? 'Zoho CRM' : 'Zoho Books'}{' '}
                        <span className="text-zinc-300">·</span>{' '}
                        <span className="text-zinc-400">
                          {log.direction === 'OUTBOUND' ? 'out' : 'in'}
                        </span>
                      </td>
                      <td className="px-3 py-2 font-mono text-[12px] text-zinc-800">
                        <span
                          className={`mr-1.5 inline-block rounded px-1.5 py-0.5 text-[10px] font-semibold ${methodCls}`}
                        >
                          {log.method}
                        </span>
                        {log.endpoint}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <span
                          className={`inline-block rounded px-1.5 py-0.5 text-[11px] font-medium tabular-nums ring-1 ring-inset ${
                            isErr
                              ? 'bg-red-50 text-red-700 ring-red-600/20'
                              : 'bg-emerald-50 text-emerald-700 ring-emerald-600/20'
                          }`}
                        >
                          {log.status_code ?? 'ERR'}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-right text-[12px] tabular-nums text-zinc-400 whitespace-nowrap">
                        {log.duration_ms != null ? `${log.duration_ms} ms` : '—'}
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="bg-zinc-50/70">
                        <td colSpan={7} className="px-5 py-3 text-[12px]">
                          <div className="grid gap-3 md:grid-cols-2">
                            <div>
                              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                                Request Payload
                              </div>
                              <pre className="max-h-48 overflow-auto rounded-md border border-zinc-200 bg-white p-2.5 font-mono text-[11px] leading-relaxed text-zinc-700">
                                {formatPayload(log.request_summary)}
                              </pre>
                            </div>
                            <div>
                              <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-400">
                                {log.error_message ? 'Error' : 'Response Payload'}
                              </div>
                              <pre className="max-h-48 overflow-auto rounded-md border border-zinc-200 bg-white p-2.5 font-mono text-[11px] leading-relaxed text-zinc-700">
                                {formatPayload(log.error_message || log.response_summary)}
                              </pre>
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
