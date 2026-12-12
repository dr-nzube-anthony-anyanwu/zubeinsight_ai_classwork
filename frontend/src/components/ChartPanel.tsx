import { AgentMessages, StatusMessage } from "@/components/StatusMessage";
import { artifactUrl } from "@/lib/api";
import { formatAmount, formatBytes, formatNumber } from "@/lib/format";
import type { AgentEnvelope, ChartType, VisualizationResult } from "@/types/analytics";
import type { ChartOutcome } from "@/types/memory";

export type ChartSlot =
  | { status: "idle" }
  | { status: "success"; data: AgentEnvelope<VisualizationResult> }
  | { status: "error"; message: string }
  | { status: "skipped"; reason: string };

// A saved chart outcome (backend) -> what this panel shows.
export function slotFromOutcome(outcome: ChartOutcome | undefined): ChartSlot {
  if (!outcome) return { status: "skipped", reason: "This chart was not drawn for this run." };
  if (outcome.status === "skipped") return { status: "skipped", reason: outcome.reason };
  if (outcome.status === "failed") return { status: "error", message: outcome.message };
  return { status: "success", data: outcome.envelope };
}

const DEFAULT_TITLES: Record<ChartType, string> = {
  bar: "Totals by category",
  line: "Totals by month",
  histogram: "Distribution of individual amounts",
};

// Shows ONE saved chart from the Visualization Agent: the PNG it drew (from
// private storage, through a short-lived link), the exact numbers it drew
// (chart_data), and its notes. It never redraws or recalculates the chart.
export function ChartPanel({ type, slot }: { type: ChartType; slot: ChartSlot }) {
  const envelope = slot.status === "success" ? slot.data : null;
  const chart = envelope?.result ?? null;
  const title = chart?.title ?? DEFAULT_TITLES[type];

  return (
    <article className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm" aria-label={title}>
      <h3 className="font-semibold text-navy">{title}</h3>

      {slot.status === "idle" ? <StatusMessage tone="info" title="Run the analysis to draw this chart." /> : null}
      {slot.status === "skipped" ? <StatusMessage tone="info" title="Not drawn">{slot.reason}</StatusMessage> : null}
      {slot.status === "error" ? (
        <StatusMessage tone="error" title="This chart could not be generated">
          <p>{slot.message}</p>
          <p>The other results on this page are still valid.</p>
        </StatusMessage>
      ) : null}
      {envelope && envelope.status !== "completed" ? <AgentMessages questions={envelope.questions} /> : null}

      {chart ? <ChartBody chart={chart} warnings={envelope?.warnings ?? []} /> : null}
    </article>
  );
}

function ChartBody({
  chart,
  warnings,
}: {
  chart: NonNullable<Extract<ChartSlot, { status: "success" }>["data"]["result"]>;
  warnings: string[];
}) {
  const data = chart.chart_data;
  const png = chart.artifacts.find((artifact) => artifact.format === "png");
  const html = chart.artifacts.find((artifact) => artifact.format === "html");
  const pngUrl = artifactUrl(png);
  const htmlUrl = artifactUrl(html);
  const isCount = data.chart_type === "histogram";

  return (
    <>
      {pngUrl ? (
        // A plain <img>: the chart is a finished PNG served by the backend.
        <img
          src={pngUrl}
          alt={`${chart.title}. ${data.labels.length} bars or points; exact values are in the table below.`}
          className="w-full rounded-lg border border-slate-100"
          loading="lazy"
        />
      ) : (
        <StatusMessage
          tone="warning"
          title={png?.missing ? "The stored chart image is missing. The values below are still saved." : "No PNG image is available for this chart."}
        />
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Values drawn in: {chart.title}</caption>
          <thead>
            <tr className="border-b border-slate-200 text-slate-600">
              <th scope="col" className="py-1 pr-4 font-medium">
                {data.label_axis}
              </th>
              <th scope="col" className="py-1 text-right font-medium">
                {data.value_axis}
              </th>
            </tr>
          </thead>
          <tbody>
            {data.labels.map((label, index) => (
              <tr key={`${label}-${index}`} className="border-b border-slate-100 last:border-0">
                <th scope="row" className="py-1 pr-4 font-normal text-slate-800">
                  {label}
                </th>
                <td className="py-1 text-right tabular-nums text-navy">
                  {isCount ? formatNumber(data.values[index]) : formatAmount(data.values[index], data.unit)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="text-xs text-slate-500">{data.footnote}</p>
      <AgentMessages warnings={warnings} />

      <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {pngUrl ? (
          <a className="link" href={pngUrl} target="_blank" rel="noopener noreferrer">
            Open PNG
          </a>
        ) : null}
        {htmlUrl ? (
          // The interactive Plotly chart is a standalone HTML file. It is
          // downloaded and opened from disk, never inserted into this page.
          <a className="link" href={htmlUrl}>
            Download interactive chart (HTML, {formatBytes(html?.size_bytes)})
          </a>
        ) : null}
      </p>
    </>
  );
}
