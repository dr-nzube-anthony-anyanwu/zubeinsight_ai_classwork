import Link from "next/link";

import { SourceBadge } from "@/components/SourceBadge";
import { StatusBadge } from "@/components/StatusBadge";
import { formatDateTime } from "@/lib/format";
import type { AnalysisSummary } from "@/types/memory";

// Saved analysis runs, newest first. "Open" reads the SAVED record; it never
// runs the agents again.
export function HistoryTable({ items, showProject = true }: { items: AnalysisSummary[]; showProject?: boolean }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
      <table className="w-full min-w-[40rem] text-left text-sm">
        <thead className="bg-surface text-slate-600">
          <tr>
            {showProject ? <th scope="col" className="px-4 py-2 font-medium">Project</th> : null}
            <th scope="col" className="px-4 py-2 font-medium">Dataset</th>
            <th scope="col" className="px-4 py-2 font-medium">Started</th>
            <th scope="col" className="px-4 py-2 font-medium">Status</th>
            <th scope="col" className="px-4 py-2 font-medium">Reports</th>
            <th scope="col" className="px-4 py-2 font-medium"><span className="sr-only">Action</span></th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} className="border-t border-slate-100 align-top">
              {showProject ? <td className="px-4 py-2 text-navy">{item.project_name ?? "—"}</td> : null}
              <td className="break-all px-4 py-2">
                {item.dataset_filename ?? "—"} <SourceBadge source={item.source} />
              </td>
              <td className="whitespace-nowrap px-4 py-2">{formatDateTime(item.created_at)}</td>
              <td className="px-4 py-2">
                <StatusBadge status={item.status} />
                {item.status === "failed" && item.error_message ? (
                  <p className="mt-1 max-w-xs text-xs text-red-900">{item.error_message}</p>
                ) : null}
              </td>
              <td className="px-4 py-2 tabular-nums">{item.ready_reports}</td>
              <td className="px-4 py-2 text-right">
                <Link className="link whitespace-nowrap" href={`/analyses/${encodeURIComponent(item.id)}`}>
                  Open analysis
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
