import { useState } from 'react';
import type { ReviewItem } from '../api';

interface Props {
  reviews: ReviewItem[];
  onResolveReview: (reviewId: number, customerId: string, customerName: string) => Promise<void>;
  onSaveItemMapping: (payload: {
    crm_product_id: string;
    crm_name: string;
    zoho_item_id: string;
    crm_sku?: string;
    zoho_item_name?: string;
  }) => Promise<void>;
}

export function ReviewsView({ reviews, onResolveReview, onSaveItemMapping }: Props) {
  const [crmProductId, setCrmProductId] = useState('');
  const [crmName, setCrmName] = useState('');
  const [zohoItemId, setZohoItemId] = useState('');
  const [savedMsg, setSavedMsg] = useState('');

  const handleMapSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!crmProductId || !crmName || !zohoItemId) return;
    await onSaveItemMapping({ crm_product_id: crmProductId, crm_name: crmName, zoho_item_id: zohoItemId });
    setSavedMsg(`Mapped ${crmName} -> ${zohoItemId}. Click Retry on the deal.`);
    setCrmProductId('');
    setCrmName('');
    setZohoItemId('');
  };

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {/* Ambiguous Customer Matches */}
      <div className="space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">
          Ambiguous Customer Matches ({reviews.length})
        </h2>
        {reviews.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-6 text-sm text-slate-500">
            No pending customer match decisions.
          </div>
        ) : (
          reviews.map((r) => (
            <div key={r.id} className="rounded-lg border border-amber-200 bg-white p-4 space-y-3">
              <div>
                <div className="text-sm font-semibold text-slate-900">{r.crm_company_name}</div>
                <div className="text-xs text-slate-500">
                  Deal: {r.deal_name} (#{r.crm_deal_id})
                </div>
              </div>
              <div className="space-y-2">
                {r.candidates.map((c) => (
                  <div
                    key={c.contact_id}
                    className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-xs"
                  >
                    <div>
                      <div className="font-medium text-slate-900">{c.contact_name}</div>
                      <div className="text-slate-500">
                        ID: {c.contact_id} {c.email ? `· ${c.email}` : ''} {c.tax_number ? `· TRN ${c.tax_number}` : ''}
                      </div>
                    </div>
                    <button
                      onClick={() => onResolveReview(r.id, c.contact_id, c.contact_name)}
                      className="rounded-md bg-slate-900 px-2.5 py-1 font-medium text-white hover:bg-slate-800"
                    >
                      Select
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ))
        )}
      </div>

      {/* Explicit Item Mapping */}
      <div className="space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">Explicit Item Mapping</h2>
        <form onSubmit={handleMapSubmit} className="space-y-3 rounded-lg border border-slate-200 bg-white p-4">
          <p className="text-xs text-slate-500">
            When a CRM product has no exact SKU/name match in Zoho Books, map it explicitly here and retry the deal.
          </p>
          <div>
            <label className="block text-xs font-medium text-slate-700">CRM Product / Line Item ID</label>
            <input
              value={crmProductId}
              onChange={(e) => setCrmProductId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="e.g. 123456789"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">CRM Product Name</label>
            <input
              value={crmName}
              onChange={(e) => setCrmName(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="e.g. Enterprise Implementation"
              required
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Zoho Books Item ID</label>
            <input
              value={zohoItemId}
              onChange={(e) => setZohoItemId(e.target.value)}
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm"
              placeholder="e.g. 48291000000012345"
              required
            />
          </div>
          {savedMsg && <div className="text-xs text-emerald-700">{savedMsg}</div>}
          <button
            type="submit"
            className="rounded-md bg-slate-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-slate-800"
          >
            Save Item Mapping
          </button>
        </form>
      </div>
    </div>
  );
}