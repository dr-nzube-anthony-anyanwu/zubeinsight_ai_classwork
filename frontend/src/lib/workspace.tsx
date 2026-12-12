"use client";

// Which dataset is selected on the Upload and Dashboard pages, and the last
// analysis settings chosen. Only a convenience for THIS tab: the real record
// of the work (projects, analyses, reports) is saved in Supabase and loaded
// again from there. The whole workspace is thrown away when the signed-in
// user changes (see AppShell), so one person's data never stays on screen
// for the next.

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import * as api from "@/lib/api";
import type { AnalysisSettings } from "@/types/analytics";
import type { SavedDataset } from "@/types/memory";

export type Loadable<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "success"; data: T }
  | { status: "error"; message: string };

type Workspace = {
  datasetId: string | null;
  dataset: Loadable<SavedDataset>;
  selectDataset: (datasetId: string) => void;
  adoptUploadedDataset: (dataset: SavedDataset) => void;
  // The settings last used for the selected dataset (pre-fills the form).
  settings: AnalysisSettings | null;
  setSettings: (settings: AnalysisSettings | null) => void;
};

const WorkspaceContext = createContext<Workspace | null>(null);

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [datasetId, setDatasetId] = useState<string | null>(null);
  const [dataset, setDataset] = useState<Loadable<SavedDataset>>({ status: "idle" });
  const [settings, setSettings] = useState<AnalysisSettings | null>(null);

  // A slow answer for a dataset that is no longer selected is ignored.
  const datasetIdRef = useRef<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  const start = useCallback((id: string) => {
    controllerRef.current?.abort();
    controllerRef.current = new AbortController();
    datasetIdRef.current = id;
    setDatasetId(id);
    setSettings(null);
    return controllerRef.current.signal;
  }, []);

  const selectDataset = useCallback(
    (id: string) => {
      if (id === datasetIdRef.current) return;
      const signal = start(id);
      setDataset({ status: "loading" });
      api
        .getDataset(id, signal)
        .then((record) => {
          if (datasetIdRef.current === id) setDataset({ status: "success", data: record });
        })
        .catch((error) => {
          if (api.isAbortError(error) || datasetIdRef.current !== id) return;
          const message =
            error instanceof api.ApiError && (error.status === 404 || error.status === 422)
              ? "This dataset was not found in your projects. Choose one from your project or upload it again."
              : api.errorMessage(error);
          setDataset({ status: "error", message });
        });
    },
    [start],
  );

  const adoptUploadedDataset = useCallback(
    (record: SavedDataset) => {
      start(record.id);
      setDataset({ status: "success", data: record });
    },
    [start],
  );

  const value = useMemo<Workspace>(
    () => ({ datasetId, dataset, selectDataset, adoptUploadedDataset, settings, setSettings }),
    [datasetId, dataset, selectDataset, adoptUploadedDataset, settings],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}

export function useWorkspace(): Workspace {
  const workspace = useContext(WorkspaceContext);
  if (!workspace) throw new Error("useWorkspace must be used inside <WorkspaceProvider>.");
  return workspace;
}
