import { useCallback, useEffect, useState } from 'react';
import { RefreshCw, LogOut, Layers, Landmark, ScrollText, ShieldAlert } from 'lucide-react';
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
  ReviewItem,
} from './api';
import { DealsView } from './components/DealsView';
import { CollectionsView } from './components/CollectionsView';
import { LogsView } from './components/LogsView';
import { ReviewsView } from './components/ReviewsView';

type Tab = 'deals' | 'collections' | 'logs' | 'reviews';

export default function App() {
  const [authed, setAuthed] = useState<boolean>(Boolean(getAuthHeader()));
  const [username, setUsername] = useState('reviewer');
  const [password, setPassword] = useState('');
  const [authError, setAuthError] = useState('');

  const [tab, setTab] = useState<Tab>('deals');
  const [deals, setDeals] = useState<DealSyncItem[]>([]);
  const [collections, setCollections] = useState<CollectionRow[]>([]);
  const [logs, setLogs] = useState<IntegrationLogRow[]>([]);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [metrics, setMetrics] = useState<ApiMetrics | null>(null);

  const [dealFilter, setDealFilter] = useState('');
  const [systemFilter, setSystemFilter] = useState('');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [syncingAll, setSyncingAll] = useState(false);

  const loadAll = useCallback(async (dFilter = dealFilter, sFilter = systemFilter) => {
    try {
      const [d, c, l, r, m] = await Promise.all([
        api.getDeals(),
        api.getCollections(),
        api.getLogs(dFilter || undefined, sFilter || undefined),
        api.getReviews(),
        api.getMetrics(),
      ]);
      setDeals(d);
      setCollections(c);
      setLogs(l);
      setReviews(r);
      setMetrics(m);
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
    setAuthCredentials(username, password);
    try {
      await api.checkAuth();
      setAuthed(true);
    } catch {
      clearAuthCredentials();
      setAuthError('Invalid reviewer credentials');
    }
  };

  if (!authed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-4">
        <form onSubmit={handleLogin} className="w-full max-w-sm space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div>
            <h1 className="text-lg font-semibold text-slate-900">CRM–Zoho Books Bridge</h1>
            <p className="text-xs text-slate-500">Sign in with reviewer credentials to view syncs & logs.</p>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Username</label>
            <input
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
              required
            />
          </div>
          {authError && <div className="text-xs text-rose-600">{authError}</div>}
          <button type="submit" className="w-full rounded-md bg-slate-900 py-2 text-sm font-medium text-white hover:bg-slate-800">
            Sign In
          </button>
        </form>
      </div>
    );
  }

  const navItems: { id: Tab; label: string; icon: typeof Layers; badge?: number }[] = [
    { id: 'deals', label: 'Deals & Milestones', icon: Layers },
    { id: 'collections', label: 'Collections', icon: Landmark },
    { id: 'logs', label: 'Integration Log', icon: ScrollText },
    { id: 'reviews', label: 'Reviews & Mapping', icon: ShieldAlert, badge: reviews.length },
  ];

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-6">
            <span className="text-sm font-semibold tracking-tight text-slate-900">CRM ↔ Zoho Books Bridge</span>
            <nav className="flex gap-1">
              {navItems.map((item) => {
                const Icon = item.icon;
                const active = tab === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => setTab(item.id)}
                    className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                      active ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {item.label}
                    {item.badge ? (
                      <span className="rounded-full bg-amber-500 px-1.5 py-0.2 text-[10px] font-semibold text-white">
                        {item.badge}
                      </span>
                    ) : null}
                  </button>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            <button
              disabled={syncingAll}
              onClick={async () => {
                setSyncingAll(true);
                try {
                  await api.runSync();
                  await loadAll();
                } finally {
                  setSyncingAll(false);
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncingAll ? 'animate-spin' : ''}`} />
              Run Sync
            </button>
            <button
              onClick={() => {
                clearAuthCredentials();
                setAuthed(false);
              }}
              className="inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs text-slate-500 hover:bg-slate-100"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {tab === 'deals' && (
          <DealsView
            deals={deals}
            metrics={metrics}
            busyId={busyId}
            onRetrySync={async (id) => {
              setBusyId(id);
              try {
                await api.syncDeal(id);
                await loadAll();
              } finally {
                setBusyId(null);
              }
            }}
            onRaiseMilestone={async (id, num) => {
              setBusyId(`${id}-m${num}`);
              try {
                await api.raiseMilestone(id, num);
                await loadAll();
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
            onResolveReview={async (rid, cid, cname) => {
              await api.resolveReview(rid, cid, cname);
              await loadAll();
            }}
            onSaveItemMapping={async (payload) => {
              await api.saveItemMapping(payload);
              await loadAll();
            }}
          />
        )}
      </main>
    </div>
  );
}