interface Props {
  status: string;
}

const STYLES: Record<string, string> = {
  COMPLETED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  paid: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  SALES_ORDER_CREATED: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  sent: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  partially_paid: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  AWAITING_CUSTOMER_REVIEW: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  UNMAPPED_ITEMS: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  FAILED_TRANSIENT: 'bg-orange-50 text-orange-700 ring-orange-600/20',
  FAILED_PERMANENT: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  overdue: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  void: 'bg-slate-100 text-slate-500 ring-slate-500/20 line-through',
};

export function StatusBadge({ status }: Props) {
  const cls = STYLES[status] ?? 'bg-slate-100 text-slate-700 ring-slate-500/20';
  return (
    <span className={`inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}>
      {status.replace(/_/g, ' ')}
    </span>
  );
}