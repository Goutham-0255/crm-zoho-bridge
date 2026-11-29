import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, LogOut, X, Eye, EyeOff } from 'lucide-react';
import {
  api,
  clearAuthCredentials,
  getAuthHeader,
  setAuthCredentials,
} from './api';
import type {
  ApiMetrics,
  CollectionRow,
  DealSyncItem,
  IntegrationLogRow,
  ItemMappingRow,
  ReviewItem,
  ZohoItemOption,
} from './api';
import { DealsView } from './components/DealsView';
import { CollectionsView } from './components/CollectionsView';
import { LogsView } from './components/LogsView';
import { ReviewsView } from './components/ReviewsView';

type Tab = 'deals' | 'collections' | 'logs' | 'reviews';

function BridgeMark() {
  return (
    <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0" fill="none">
      <rect width="24" height="24" rx="5" fill="#18181B" />
      <path
        d="M5.5 16C5.5 11.8 8.4 8.5 12 8.5C15.6 8.5 18.5 11.8 18.5 16"
        stroke="#FFFFFF"
        strokeWidth="1.75"
        strokeLinecap="round"
      />
      <path d="M4.5 16H19.5" stroke="#A1A1AA" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M9.5 9.8V16M14.5 9.8V16" stroke="#FFFFFF" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export default function App() {
  const [authed, setAuthed] = useState<boolean>(Boolean(getAuthHeader()));
  const [username, setUsername] = useState('reviewer');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [signingIn, setSigningIn] = useState(false);
  const [authError, setAuthError] = useState('');

  const [tab, setTab] = useState<Tab>('deals');
  const [deals, setDeals] = useState<DealSyncItem[]>([]);
  const [collections, setCollections] = useState<CollectionRow[]>([]);
  const [logs, setLogs] = useState<IntegrationLogRow[]>([]);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [itemMappings, setItemMappings] = useState<ItemMappingRow[]>([]);
  const [zohoItems, setZohoItems] = useState<ZohoItemOption[]>([]);
  const [metrics, setMetrics] = useState<ApiMetrics | null>(null);

  const [dealFilter, setDealFilter] = useState('');
  const [systemFilter, setSystemFilter] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [syncingAll, setSyncingAll] = useState(false);
  const [notice, setNotice] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  const loadAll = useCallback(async (dFilter = dealFilter, sFilter = systemFilter) => {
    try {
      const [d, c, l, r, m, mappings, items] = await Promise.all([
        api.getDeals(),
        api.getCollections(),
        api.getLogs(dFilter || undefined, sFilter || undefined),
        api.getReviews(),
        api.getMetrics(),
        api.getItemMappings().catch(() => []),
        api.getZohoItems().catch(() => []),
      ]);
      setDeals(d);
      setCollections(c);
      setLogs(l);
      setReviews(r);
      setMetrics(m);
      setItemMappings(mappings);
      setZohoItems(items);
      setAuthed(true);
    } catch (err) {
      if (err instanceof Error && err.message === 'UNAUTHORIZED') {
        setAuthed(false);
      }
    }
  }, [dealFilter, systemFilter]);

  useEffect(() => {
    if (authed) {
      loadAll();
    }
  }, [authed, loadAll]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError('');
    setSigningIn(true);
    setAuthCredentials(username, password);
    try {
      await api.checkAuth();
      setAuthed(true);
    } catch (err) {
      clearAuthCredentials();
      if (err instanceof Error && err.message !== 'UNAUTHORIZED') {
        setAuthError(`Connection error: ${err.message}`);
      } else {
        setAuthError('Invalid username or password');
      }
    } finally {
      setSigningIn(false);
    }
  };

  /* ── Login Screen ── */
  if (!authed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAFAFA] px-4">
        <div className="w-full max-w-[340px] rounded-lg border border-zinc-200 bg-white p-6">
          <div className="mb-6 flex items-center gap-2.5">
            <BridgeMark />
            <div>
              <h1 className="text-base font-semibold tracking-tight text-zinc-900">
                Bridge
              </h1>
              <p className="text-[12px] text-zinc-500">
                CRM &amp; Zoho Books sync console
              </p>
            </div>
          </div>
          <form onSubmit={handleLogin} className="space-y-3">
            <div>
              <label className="mb-1 block text-[12px] font-medium text-zinc-700">
                Username
              </label>
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="w-full rounded-md border border-zinc-200 bg-white px-3 py-1.5 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-[12px] font-medium text-zinc-700">
                Password
              </label>
              <div className="relative">
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-md border border-zinc-200 bg-white py-1.5 pl-3 pr-9 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                  placeholder="••••••••"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute inset-y-0 right-0 flex items-center px-2.5 text-zinc-400 hover:text-zinc-700"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                </button>
              </div>
            </div>
            {authError && <p className="text-[12px] text-red-600">{authError}</p>}
            <button
              type="submit"
              disabled={signingIn}
              className="mt-1 w-full rounded-md bg-zinc-900 py-2 text-[13px] font-medium text-white transition hover:bg-zinc-800 disabled:opacity-50"
            >
              {signingIn ? 'Signing in…' : 'Sign in'}
            </button>
          </form>
        </div>
      </div>
    );
  }

  const attentionCount =
    reviews.length +
    deals.filter((d) => d.sync_status === 'UNMAPPED_ITEMS').length;

  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: 'deals', label: 'Deals' },
    { id: 'collections', label: 'Collections' },
    { id: 'logs', label: 'Logs' },
    { id: 'reviews', label: 'Reviews & Mapping', count: attentionCount },
  ];

  return (
    <div className="min-h-screen bg-[#FAFAFA]">
      {/* Header */}
      <header className="sticky top-0 z-20 border-b border-zinc-200 bg-white">
        <div className="mx-auto flex h-12 max-w-6xl items-center justify-between px-4">
          <div className="flex h-full items-center gap-6">
            <div className="flex items-center gap-2">
              <BridgeMark />
              <span className="text-sm font-semibold tracking-tight text-zinc-900">
                Bridge
              </span>
            </div>

            <nav className="flex h-full items-stretch gap-1">
              {tabs.map((t) => {
                const active = tab === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => setTab(t.id)}
                    className={`inline-flex items-center gap-1.5 border-b-2 px-2.5 text-[13px] font-medium transition ${
                      active
                        ? 'border-zinc-900 text-zinc-900'
                        : 'border-transparent text-zinc-500 hover:text-zinc-800'
                    }`}
                  >
                    {t.label}
                    {(t.count ?? 0) > 0 && (
                      <span className="rounded-full bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold leading-none text-amber-800">
                        {t.count}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              disabled={syncingAll}
              onClick={async () => {
                setSyncingAll(true);
                setNotice(null);
                try {
                  const res = await api.runSync();
                  await loadAll();
                  const z = res.zoho_to_crm;
                  const c = res.crm_to_zoho;
                  setNotice({
                    kind: 'ok',
                    text: `Sync complete · ${c?.new_deals_synced ?? 0} new deals pushed, ${z.invoices_checked} invoices checked, ${z.crm_deals_updated} CRM updates.`,
                  });
                } catch (err) {
                  setNotice({
                    kind: 'err',
                    text: err instanceof Error ? err.message : 'Sync failed',
                  });
                } finally {
                  setSyncingAll(false);
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-zinc-200 bg-white px-2.5 py-1 text-[12px] font-medium text-zinc-700 transition hover:bg-zinc-50 disabled:opacity-40"
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${syncingAll ? 'animate-spin' : ''}`}
              />
              {syncingAll ? 'Syncing…' : 'Sync'}
            </button>
            <button
              onClick={() => {
                clearAuthCredentials();
                setAuthed(false);
              }}
              className="rounded-md p-1.5 text-zinc-400 transition hover:bg-zinc-100 hover:text-zinc-700"
              title="Sign out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      {/* Main */}
      <main className="mx-auto max-w-6xl px-4 py-5 space-y-4">
        {notice && (
          <div
            className={`flex items-center justify-between rounded-md border px-3 py-2 text-[12px] ${
              notice.kind === 'ok'
                ? 'border-emerald-200 bg-emerald-50/70 text-emerald-800'
                : 'border-red-200 bg-red-50/70 text-red-800'
            }`}
          >
            <span>{notice.text}</span>
            <button
              onClick={() => setNotice(null)}
              className="rounded p-0.5 opacity-60 hover:opacity-100"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        )}

        {tab === 'deals' && (
          <DealsView
            deals={deals}
            metrics={metrics}
            busyId={busyId}
            onOpenReviews={() => setTab('reviews')}
            onRetrySync={async (id) => {
              setBusyId(id);
              setNotice(null);
              try {
                const res = await api.syncDeal(id);
                await loadAll();
                setNotice({
                  kind: res.last_error ? 'err' : 'ok',
                  text: res.last_error
                    ? `Deal ${id}: ${res.last_error}`
                    : `Deal ${id} synced (${res.sync_status}).`,
                });
              } catch (err) {
                setNotice({
                  kind: 'err',
                  text: err instanceof Error ? err.message : 'Deal sync failed',
                });
              } finally {
                setBusyId(null);
              }
            }}
            onRaiseMilestone={async (id, num) => {
              setBusyId(`${id}-m${num}`);
              setNotice(null);
              try {
                const res = await api.raiseMilestone(id, num);
                await loadAll();
                setNotice({
                  kind: 'ok',
                  text: `Milestone ${res.milestone_number} invoice created (${res.status}).`,
                });
              } catch (err) {
                setNotice({
                  kind: 'err',
                  text:
                    err instanceof Error
                      ? err.message
                      : `Failed to raise M${num}`,
                });
              } finally {
                setBusyId(null);
              }
            }}
          />
        )}

        {tab === 'collections' && <CollectionsView rows={collections} />}

        {tab === 'logs' && (
          <LogsView
            logs={logs}
            dealFilter={dealFilter}
            systemFilter={systemFilter}
            onFilterChange={(d, s) => {
              setDealFilter(d);
              setSystemFilter(s);
              loadAll(d, s);
            }}
          />
        )}

        {tab === 'reviews' && (
          <ReviewsView
            reviews={reviews}
            deals={deals}
            itemMappings={itemMappings}
            zohoItems={zohoItems}
            onResolveReview={async (rid, cid, cname) => {
              setNotice(null);
              try {
                await api.resolveReview(rid, cid, cname);
                await loadAll();
                setNotice({
                  kind: 'ok',
                  text: `Matched customer "${cname}" and queued deal sync.`,
                });
              } catch (err) {
                setNotice({
                  kind: 'err',
                  text:
                    err instanceof Error
                      ? err.message
                      : 'Failed to resolve review',
                });
              }
            }}
            onSaveItemMapping={async (payload) => {
              setNotice(null);
              try {
                await api.saveItemMapping(payload);
                await loadAll();
                setNotice({
                  kind: 'ok',
                  text: `Mapped "${payload.crm_name}" → ${payload.zoho_item_name ?? payload.zoho_item_id}. Click Re-sync on the blocked deal.`,
                });
              } catch (err) {
                setNotice({
                  kind: 'err',
                  text:
                    err instanceof Error
                      ? err.message
                      : 'Failed to save item mapping',
                });
              }
            }}
            onDeleteItemMapping={async (mappingId) => {
              setNotice(null);
              try {
                await api.deleteItemMapping(mappingId);
                await loadAll();
              } catch (err) {
                setNotice({
                  kind: 'err',
                  text:
                    err instanceof Error
                      ? err.message
                      : 'Failed to delete mapping',
                });
              }
            }}
            onRetryDeal={async (dealId) => {
              setNotice(null);
              try {
                const res = await api.syncDeal(dealId);
                await loadAll();
                setNotice({
                  kind: res.last_error ? 'err' : 'ok',
                  text: res.last_error
                    ? `Deal ${dealId}: ${res.last_error}`
                    : `Deal ${dealId} synced (${res.sync_status}).`,
                });
              } catch (err) {
                setNotice({
                  kind: 'err',
                  text:
                    err instanceof Error
                      ? err.message
                      : 'Failed to re-sync deal',
                });
              }
            }}
          />
        )}
      </main>
    </div>
  );
}
