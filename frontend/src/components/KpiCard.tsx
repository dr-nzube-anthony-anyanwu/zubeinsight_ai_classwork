// A reusable metric card. It receives text that is ALREADY formatted from a
// backend value (see lib/format.ts) and never calculates anything itself.
export function KpiCard({
  label,
  value,
  definition,
}: {
  label: string;
  value: string;
  // What the number means, so the card can be understood on its own.
  definition: string;
}) {
  return (
    <div className="flex flex-col rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <dt className="text-sm font-medium text-slate-600">{label}</dt>
      <dd className="order-first mb-1 text-2xl font-bold tracking-tight text-navy sm:text-3xl">{value}</dd>
      <dd className="mt-2 text-xs leading-relaxed text-slate-500">{definition}</dd>
    </div>
  );
}
