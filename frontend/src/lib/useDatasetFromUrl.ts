"use client";

import { useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { useWorkspace } from "@/lib/workspace";

// The dataset id lives in the address (/dashboard?dataset=<id>), so a refresh
// or a shared link still knows WHICH dataset to show. The file itself is
// reloaded from the backend (GET /datasets/{id}).
export function useDatasetFromUrl(): string | null {
  const searchParams = useSearchParams();
  const { datasetId, selectDataset } = useWorkspace();
  const fromUrl = searchParams.get("dataset");

  useEffect(() => {
    if (fromUrl && fromUrl !== datasetId) selectDataset(fromUrl);
  }, [fromUrl, datasetId, selectDataset]);

  return fromUrl ?? datasetId;
}
