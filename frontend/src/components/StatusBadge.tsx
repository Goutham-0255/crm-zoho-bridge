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
  FAILED_PERMANENT: 'bg-red-50 text-red-700 ring-red-600/20',
  overdue: 'bg-red-50 text-red-700 ring-red-600/20',
  void: 'bg-zinc-100 text-zinc-400 ring-zinc-300/60 line-through',
  draft: 'bg-zinc-100 text-zinc-600 ring-zinc-300/60',
  not_created: 'bg-zinc-50 text-zinc-400 ring-zinc-200',
};

const LABELS: Record<string, string> = {
  SALES_ORDER_CREATED: 'SO Created',
  COMPLETED: 'Completed',
  AWAITING_CUSTOMER_REVIEW: 'Customer Review',
  UNMAPPED_ITEMS: 'Unmapped Items',
  FAILED_TRANSIENT: 'Retrying',
  FAILED_PERMANENT: 'Failed',
  partially_paid: 'Partial',
  not_created: 'Not Created',
};

export function StatusBadge({ status }: Props) {
  const cls = STYLES[status] ?? 'bg-zinc-100 text-zinc-600 ring-zinc-300/60';
  const label = LABELS[status] ?? status.replace(/_/g, ' ');
  return (
    <span
      className={`inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-medium leading-none ring-1 ring-inset ${cls}`}
    >
      {label}
    </span>
  );
}
