import { useState } from 'react';
import { AlertTriangle, Trash2 } from 'lucide-react';
import type { DealSyncItem, ItemMappingRow, ReviewItem, ZohoItemOption } from '../api';

interface Props {
  reviews: ReviewItem[];
  deals: DealSyncItem[];
  itemMappings: ItemMappingRow[];
  zohoItems: ZohoItemOption[];
  onResolveReview: (reviewId: number, customerId: string, customerName: string) => Promise<void>;
  onSaveItemMapping: (payload: {
    crm_product_id: string;
    crm_name: string;
    zoho_item_id: string;
    crm_sku?: string;
    zoho_item_name?: string;
  }) => Promise<void>;
  onDeleteItemMapping: (mappingId: number) => Promise<void>;
  onRetryDeal: (dealId: string) => Promise<void>;
}

export function ReviewsView({
  reviews,
  deals,
  itemMappings,
  zohoItems,
  onResolveReview,
  onSaveItemMapping,
  onDeleteItemMapping,
  onRetryDeal,
}: Props) {
  const [crmProductId, setCrmProductId] = useState('');
  const [crmName, setCrmName] = useState('');
  const [zohoItemId, setZohoItemId] = useState('');
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [retryingDealId, setRetryingDealId] = useState<string | null>(null);
  const [savingMap, setSavingMap] = useState(false);

  const unmappedDeals = deals.filter((d) => d.sync_status === 'UNMAPPED_ITEMS');

  const handleMapSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!crmProductId.trim() || !crmName.trim() || !zohoItemId.trim()) return;
    setSavingMap(true);
    try {
      const selectedItem = zohoItems.find((i) => i.item_id === zohoItemId.trim());
      await onSaveItemMapping({
        crm_product_id: crmProductId.trim(),
        crm_name: crmName.trim(),
        zoho_item_id: zohoItemId.trim(),
        zoho_item_name: selectedItem?.name,
      });
      setCrmProductId('');
      setCrmName('');
      setZohoItemId('');
    } finally {
      setSavingMap(false);
    }
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {/* Left: Customer Match Reviews */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-[13px] font-semibold text-zinc-900">
            Customer Match Queue
          </h2>
          {reviews.length > 0 && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[11px] font-medium text-amber-800">
              {reviews.length} pending
            </span>
          )}
        </div>

        {reviews.length === 0 ? (
          <div className="rounded-lg border border-zinc-200 bg-white px-4 py-8 text-center text-[13px] text-zinc-400">
            No ambiguous customer matches pending review.
          </div>
        ) : (
          reviews.map((r) => (
            <div
              key={r.id}
              className="space-y-2.5 rounded-lg border border-zinc-200 bg-white p-3.5"
            >
              <div>
                <div className="text-[13px] font-semibold text-zinc-900">
                  {r.crm_company_name}
                </div>
                <div className="text-[11px] text-zinc-500">
                  Deal: {r.deal_name} · <span className="font-mono">{r.crm_deal_id}</span>
                </div>
              </div>
              <div className="space-y-1.5">
                {r.candidates.map((c) => {
                  const busy = resolvingId === `${r.id}-${c.contact_id}`;
                  return (
                    <div
                      key={c.contact_id}
                      className="flex items-center justify-between gap-2 rounded-md border border-zinc-200 px-3 py-2 text-[12px]"
                    >
                      <div className="min-w-0">
                        <div className="font-medium text-zinc-900 truncate">
                          {c.contact_name}
                        </div>
                        <div className="text-[11px] text-zinc-400 truncate">
                          <span className="font-mono">{c.contact_id}</span>
                          {c.email && ` · ${c.email}`}
                          {c.tax_number && ` · TRN ${c.tax_number}`}
                        </div>
                      </div>
                      <button
                        disabled={resolvingId !== null}
                        onClick={async () => {
                          setResolvingId(`${r.id}-${c.contact_id}`);
                          try {
                            await onResolveReview(r.id, c.contact_id, c.contact_name);
                          } finally {
                            setResolvingId(null);
                          }
                        }}
                        className="shrink-0 rounded bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
                      >
                        {busy ? 'Resolving…' : 'Select'}
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          ))
        )}
      </div>

      {/* Right: Item Mapping */}
      <div className="space-y-4">
        {unmappedDeals.length > 0 && (
          <div className="space-y-2">
            <h2 className="text-[13px] font-semibold text-zinc-900">
              Deals Blocked on Item Mapping
            </h2>
            {unmappedDeals.map((d) => {
              const guessedId = `desc-${d.crm_deal_id}-1`;
              const errPrefix = 'Unmapped or ambiguous items (never guessed): ';
              const parsedName = d.last_error?.startsWith(errPrefix)
                ? d.last_error.slice(errPrefix.length).split(',')[0].trim()
                : d.deal_name;
              return (
                <div
                  key={d.id}
                  className="flex items-start justify-between gap-2 rounded-lg border border-amber-200 bg-amber-50/60 px-3 py-2.5 text-[12px]"
                >
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                    <div>
                      <div className="font-medium text-zinc-900">
                        {d.deal_name}{' '}
                        <span className="font-mono text-[11px] text-zinc-500">
                          ({guessedId})
                        </span>
                      </div>
                      <div className="text-zinc-600">{d.last_error}</div>
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setCrmProductId(guessedId);
                        setCrmName(parsedName);
                      }}
                      className="rounded border border-amber-300 bg-white px-2 py-1 text-[11px] font-medium text-amber-900 hover:bg-amber-100"
                    >
                      Fill form
                    </button>
                    <button
                      type="button"
                      disabled={retryingDealId === d.crm_deal_id}
                      onClick={async () => {
                        setRetryingDealId(d.crm_deal_id);
                        try {
                          await onRetryDeal(d.crm_deal_id);
                        } finally {
                          setRetryingDealId(null);
                        }
                      }}
                      className="rounded bg-zinc-900 px-2 py-1 text-[11px] font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
                    >
                      {retryingDealId === d.crm_deal_id ? 'Syncing…' : 'Re-sync'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        <div className="space-y-2.5">
          <h2 className="text-[13px] font-semibold text-zinc-900">
            Explicit Item Mapping
          </h2>
          <form
            onSubmit={handleMapSubmit}
            className="space-y-2.5 rounded-lg border border-zinc-200 bg-white p-3.5"
          >
            <p className="text-[12px] text-zinc-500">
              Map a CRM product or line item to a Zoho Books item when automatic SKU/name matching fails.
            </p>
            <div className="grid gap-2">
              <input
                value={crmProductId}
                onChange={(e) => setCrmProductId(e.target.value)}
                className="w-full rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                placeholder="CRM Product ID (e.g. desc-1465335000000486507-1)"
                required
              />
              <input
                value={crmName}
                onChange={(e) => setCrmName(e.target.value)}
                className="w-full rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                placeholder="CRM Product Name (e.g. Enterprise Implementation)"
                required
              />
              {zohoItems.length > 0 ? (
                <select
                  value={zohoItemId}
                  onChange={(e) => setZohoItemId(e.target.value)}
                  className="w-full rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[13px] text-zinc-900 focus:border-zinc-900 focus:outline-none"
                  required
                >
                  <option value="">Select Zoho Books Item…</option>
                  {zohoItems.map((item) => (
                    <option key={item.item_id} value={item.item_id}>
                      {item.name}
                      {item.sku ? ` (${item.sku})` : ''} — ID: {item.item_id}
                    </option>
                  ))}
                </select>
              ) : (
                <input
                  value={zohoItemId}
                  onChange={(e) => setZohoItemId(e.target.value)}
                  className="w-full rounded-md border border-zinc-200 bg-white px-2.5 py-1.5 text-[13px] text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-900 focus:outline-none"
                  placeholder="Zoho Books Item ID"
                  required
                />
              )}
            </div>
            <button
              type="submit"
              disabled={savingMap}
              className="rounded-md bg-zinc-900 px-3 py-1.5 text-[13px] font-medium text-white hover:bg-zinc-800 disabled:opacity-40"
            >
              {savingMap ? 'Saving…' : 'Save Mapping'}
            </button>
          </form>
        </div>

        {/* Saved Mappings */}
        <div className="space-y-2">
          <h3 className="text-[12px] font-semibold uppercase tracking-wider text-zinc-400">
            Saved Mappings ({itemMappings.length})
          </h3>
          <div className="overflow-hidden rounded-lg border border-zinc-200 bg-white">
            {itemMappings.length === 0 ? (
              <div className="px-4 py-5 text-center text-[12px] text-zinc-400">
                No explicit mappings configured yet.
              </div>
            ) : (
              <div className="divide-y divide-zinc-100">
                {itemMappings.map((m) => (
                  <div
                    key={m.id}
                    className="flex items-center justify-between gap-3 px-3.5 py-2 text-[12px]"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-zinc-900 truncate">
                        {m.crm_name} → {m.zoho_item_name ?? m.zoho_item_id}
                      </div>
                      <div className="font-mono text-[11px] text-zinc-400 truncate">
                        {m.crm_product_id} → {m.zoho_item_id}
                      </div>
                    </div>
                    <button
                      onClick={() => onDeleteItemMapping(m.id)}
                      className="rounded p-1 text-zinc-400 hover:bg-zinc-100 hover:text-red-600"
                      title="Delete mapping"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
