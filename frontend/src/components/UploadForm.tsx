"use client";

import Link from "next/link";
import { useId, useRef, useState, type FormEvent } from "react";

import { StatusMessage } from "@/components/StatusMessage";
import { errorMessage, uploadProjectDataset } from "@/lib/api";
import { ACCEPTED_EXTENSIONS, checkUploadFile, formatBytes } from "@/lib/format";
import { useWorkspace } from "@/lib/workspace";
import type { SavedDataset } from "@/types/memory";

type UploadState =
  | { status: "idle" }
  | { status: "uploading"; filename: string }
  | { status: "success"; upload: SavedDataset }
  | { status: "error"; message: string };

// Uploads one file INTO a project. The backend checks it, stores the file in
// the private "datasets" bucket and saves its record in the project.
export function UploadForm({ projectId, onUploaded }: { projectId: string; onUploaded?: () => void }) {
  const { adoptUploadedDataset } = useWorkspace();
  const inputId = useId();
  const helpId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  // Choosing a file is NOT an upload. We only remember the choice here.
  const [file, setFile] = useState<File | null>(null);
  const [state, setState] = useState<UploadState>({ status: "idle" });
  const uploading = state.status === "uploading";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (uploading) return;

    // Quick checks in the browser. The backend checks again.
    const problem = checkUploadFile(file);
    if (problem || !file) {
      setState({ status: "error", message: problem ?? "Choose a file first." });
      inputRef.current?.focus();
      return;
    }

    setState({ status: "uploading", filename: file.name });
    try {
      const upload = await uploadProjectDataset(projectId, file);
      // Success only now: the file is stored and its record is saved.
      adoptUploadedDataset(upload);
      setState({ status: "success", upload });
      onUploaded?.();
    } catch (error) {
      setState({ status: "error", message: errorMessage(error) });
    }
  }

  return (
    <div className="space-y-4">
      <form onSubmit={handleSubmit} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm" noValidate>
        <div className="space-y-2">
          <label htmlFor={inputId} className="block font-semibold text-navy">
            Dataset file
          </label>
          <input
            ref={inputRef}
            id={inputId}
            type="file"
            accept={ACCEPTED_EXTENSIONS.join(",")}
            aria-describedby={helpId}
            disabled={uploading}
            onChange={(event) => {
              setFile(event.target.files?.[0] ?? null);
              setState({ status: "idle" });
            }}
            className="block w-full cursor-pointer rounded-lg border border-slate-300 bg-surface text-sm text-slate-700 file:mr-4 file:cursor-pointer file:border-0 file:bg-navy file:px-4 file:py-2 file:font-semibold file:text-white hover:file:bg-navy/90"
          />
          <p id={helpId} className="text-sm text-slate-600">
            Supported: <strong>.csv</strong> (UTF-8) and <strong>.xlsx</strong> (first sheet). Up to 5 MB, 20,000 rows and
            60 columns.
          </p>
          <p className="text-sm text-slate-700" aria-live="polite">
            {file ? (
              <>
                Selected: <strong className="break-all">{file.name}</strong> ({formatBytes(file.size)}).{" "}
                {state.status === "success" ? "Uploaded." : "Not uploaded yet."}
              </>
            ) : (
              "No file selected."
            )}
          </p>
        </div>

        <button type="submit" className="btn-primary" disabled={uploading} aria-busy={uploading}>
          {uploading ? "Uploading…" : "Upload"}
        </button>
      </form>

      {state.status === "uploading" ? (
        <StatusMessage tone="loading" title={`Uploading ${state.filename}…`}>
          <p>The backend is checking the file and storing it privately in Supabase.</p>
        </StatusMessage>
      ) : null}

      {state.status === "error" ? (
        <StatusMessage tone="error" title="Upload failed">
          <p>{state.message}</p>
        </StatusMessage>
      ) : null}

      {state.status === "success" ? <UploadSuccess upload={state.upload} /> : null}
    </div>
  );
}

function UploadSuccess({ upload }: { upload: SavedDataset }) {
  const { profile } = upload;
  // Shown exactly as the backend counted them, column by column.
  const columnsWithGaps = Object.entries(profile.missing_values).filter(([, count]) => count > 0);

  return (
    <StatusMessage tone="success" title={`Uploaded ${upload.filename}`}>
      <p>
        Saved in project <strong>{upload.project_name}</strong> as dataset{" "}
        <code className="break-all">{upload.id}</code>. The file is stored privately in your account.
      </p>
      <p>
        It found {profile.rows} rows and {profile.columns} columns: {profile.column_names.join(", ")}.
      </p>
      <p>
        Duplicate rows: {profile.duplicate_rows}. Empty cells:{" "}
        {columnsWithGaps.length === 0
          ? "none"
          : columnsWithGaps.map(([column, count]) => `${column} ${count}`).join(", ")}
        .
      </p>
      <p className="pt-2">
        <Link href={`/dashboard?dataset=${encodeURIComponent(upload.id)}`} className="btn-primary inline-block">
          Continue to the dashboard →
        </Link>
      </p>
    </StatusMessage>
  );
}
