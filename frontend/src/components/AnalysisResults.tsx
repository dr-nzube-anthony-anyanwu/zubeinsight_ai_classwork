import { KpiCard } from "@/components/KpiCard";
import { formatAmount, formatChange, formatNumber, formatPercent } from "@/lib/format";
import type { AgentEnvelope, AnalyticsDefinitions, AnalyticsResult } from "@/types/analytics";

// The saved Analytics Agent result, shown exactly as it was returned.

export function KpiSection({ envelope, result }: { envelope: AgentEnvelope<AnalyticsResult>; result: AnalyticsResult }) {
  const definitions = (envelope.definitions ?? null) as AnalyticsDefinitions | null;
  const currency = definitions?.currency ?? null;
  const column = definitions?.value_column ?? "amount";
  const { metrics } = result;
  const comparison = result.period_comparison ?? null;

  return (
    <section aria-labelledby="kpi-heading" className="space-y-3">
      <h2 id="kpi-heading" className="text-lg font-semibold text-navy">
        Key metrics
      </h2>
      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Included records"
          value={formatNumber(metrics.record_count)}
          definition={
            definitions
              ? `Rows used in the calculation: ${definitions.rows_included} of ${definitions.rows_in_file} rows in the file.`
              : "Rows used in the calculation."
          }
        />
        <KpiCard
          label={`Total ${column}`}
          value={formatAmount(metrics.total, currency)}
          definition={`Sum of ${column} over the included records.${currency ? "" : " No currency was given, so units are the file's own."}`}
        />
        <KpiCard
          label="Average per record"
          value={formatAmount(metrics.average_per_record, currency)}
          definition={definitions?.average ?? "Total divided by included records."}
        />
        {comparison ? (
          <KpiCard
            label={`Change ${comparison.previous_period} → ${comparison.current_period}`}
            value={formatChange(comparison.absolute_change, currency)}
            definition={`${formatPercent(comparison.percentage_change)} between the last two months with records. Not a trend, and not a cause.`}
          />
        ) : null}
      </dl>
    </section>
  );
}

// The grouped numbers exactly as the Analytics Agent returned them.
export function GroupedResults({ result, currency }: { result: AnalyticsResult; currency: string | null }) {
  const categories = result.category_totals ?? [];
  const periods = result.period_totals ?? [];
  if (!categories.length && !periods.length) return null;

  return (
    <details className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
      <summary className="cursor-pointer font-semibold text-navy">Grouped results (record counts and date coverage)</summary>
      <div className="mt-3 grid gap-6 md:grid-cols-2">
        {categories.length ? (
          <table className="w-full text-left text-sm">
            <caption className="mb-1 text-left font-medium text-slate-600">By category</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-1">Category</th>
                <th scope="col" className="py-1 text-right">Total</th>
                <th scope="col" className="py-1 text-right">Records</th>
              </tr>
            </thead>
            <tbody>
              {categories.map((row) => (
                <tr key={row.category} className="border-b border-slate-100 last:border-0">
                  <th scope="row" className="py-1 font-normal">{row.category}</th>
                  <td className="py-1 text-right tabular-nums">{formatAmount(row.total, currency)}</td>
                  <td className="py-1 text-right tabular-nums">{formatNumber(row.records)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
        {periods.length ? (
          <table className="w-full text-left text-sm">
            <caption className="mb-1 text-left font-medium text-slate-600">By month (supplied records only)</caption>
            <thead>
              <tr className="border-b border-slate-200 text-slate-600">
                <th scope="col" className="py-1">Month</th>
                <th scope="col" className="py-1 text-right">Total</th>
                <th scope="col" className="py-1 text-right">Dates covered</th>
              </tr>
            </thead>
            <tbody>
              {periods.map((row) => (
                <tr key={row.period} className="border-b border-slate-100 last:border-0">
                  <th scope="row" className="py-1 font-normal">{row.period}</th>
                  <td className="py-1 text-right tabular-nums">{formatAmount(row.total, currency)}</td>
                  <td className="py-1 text-right text-xs">
                    {row.first_date} to {row.last_date}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </div>
    </details>
  );
}
