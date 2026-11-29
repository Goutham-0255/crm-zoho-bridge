import { Fragment, useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { IntegrationLogRow } from '../api';

interface Props {
  logs: IntegrationLogRow[];
  dealFilter: string;
  systemFilter: string;
  onFilterChange: (dealId: string, system: string) => void;
}

export function LogsView({ logs, dealFilter, systemFilter, onFilterChange }: Props) {
  const [expandedId, setExpandedId] = useState<number | null>(null);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <input
          type="text"
          value={dealFilter}
          onChange={(e) => onFilterChange(e.target.value, systemFilter)}
          placeholder="Filter by CRM Deal ID..."
          className="w-60 rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-500 focus:outline-none"
        />
        <select
          value={systemFilter}
          onChange={(e) => onFilterChange(dealFilter, e.target.value)}
          className="rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-500 focus:outline-none"
        >
          <option value="">All Systems</option>
          <option value="ZOHO">Zoho Books</option>
          <option value="HUBSPOT">HubSpot CRM</option>
        </select>
        <span className="ml-auto text-xs text-slate-500">{logs.length} calls shown</span>
      </div>

      <div className="overflow-hidden rounded-lg border border-slate-200 bg-white">
        <table className="min-w-full divide-y divide-slate-200 text-sm">
          <thead className="bg-slate-50 text-left text-xs font-medium uppercase tracking-wider text-slate-500">
            <tr>
              <th className="w-8 px-3 py-3"></th>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Deal ID</th>
              <th className="px-4 py-3">System</th>
              <th className="px-4 py-3">Request</th>
              <th className="px-4 py-3 text-right">Status</th>
              <th className="px-4 py-3 text-right">Latency</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 bg-white">
            {logs.length === 0 && (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-slate-500">
                  No API calls logged yet.
                </td>
              </tr>
            )}
            {logs.map((log) => {
              const isOpen = expandedId === log.id;
              const isErr = (log.status_code ?? 200) >= 400 || Boolean(log.error_message);
              return (
                <Fragment key={log.id}>
                  <tr
                    onClick={() => setExpandedId(isOpen ? null : log.id)}
                    className="cursor-pointer hover:bg-slate-50"
                  >
                    <td className="px-3 py-2.5 text-slate-400">
                      {isOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                    </td>
                    <td className="px-4 py-2.5 text-xs tabular-nums text-slate-500">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-700">{log.crm_deal_id ?? '—'}</td>
                    <td className="px-4 py-2.5 text-xs font-medium text-slate-700">
                      {log.system} · {log.direction}
                    </td>
                    <td className="px-4 py-2.5 font-mono text-xs text-slate-800">
                      <span className="font-semibold">{log.method}</span> {log.endpoint}
                    </td>
                    <td className="px-4 py-2.5 text-right tabular-nums">
                      <span
                        className={`rounded px-1.5 py-0.5 text-xs font-medium ${
                          isErr ? 'bg-rose-50 text-rose-700' : 'bg-emerald-50 text-emerald-700'
                        }`}
                      >
                        {log.status_code ?? 'ERR'}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 text-right text-xs tabular-nums text-slate-500">
                      {log.duration_ms != null ? `${log.duration_ms} ms` : '—'}
                    </td>
                  </tr>
                  {isOpen && (
                    <tr className="bg-slate-50/70">
                      <td colSpan={7} className="px-6 py-3 text-xs">
                        <div className="grid gap-3 md:grid-cols-2">
                          <div>
                            <div className="mb-1 font-semibold text-slate-600">Request Summary</div>
                            <pre className="max-h-40 overflow-auto rounded border border-slate-200 bg-white p-2 font-mono text-[11px] text-slate-800">
                              {log.request_summary || '—'}
                            </pre>
                          </div>
                          <div>
                            <div className="mb-1 font-semibold text-slate-600">Response / Error</div>
                            <pre className="max-h-40 overflow-auto rounded border border-slate-200 bg-white p-2 font-mono text-[11px] text-slate-800">
                              {log.error_message || log.response_summary || '—'}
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
  );
}