import type { Metadata } from "next";

import { ProjectView } from "@/components/ProjectView";
import { RequireSignIn } from "@/components/RequireSignIn";

export const metadata: Metadata = { title: "Project · ZANYRA Mini" };

// ProjectView reads the project id from the address (useParams).
export default function ProjectPage() {
  return (
    <RequireSignIn>
      <ProjectView />
    </RequireSignIn>
  );
}
