import type { Metadata } from "next";

import { ProjectsView } from "@/components/ProjectsView";
import { RequireSignIn } from "@/components/RequireSignIn";

export const metadata: Metadata = { title: "Projects · ZANYRA Mini" };

export default function ProjectsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy sm:text-3xl">Projects</h1>
        <p className="mt-1 text-slate-600">A project keeps related datasets, analyses and reports together.</p>
      </div>
      <RequireSignIn>
        <ProjectsView />
      </RequireSignIn>
    </div>
  );
}
