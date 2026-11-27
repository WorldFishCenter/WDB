"use client";

import { Header, StatusDot } from "@/components/Header";
import { useIngestion } from "@/lib/ingestion/store";

/**
 * The shared app bar for the write-side views, with their own status: whether the ingestion
 * service is reachable, and which role this view acts as.
 */
export function IngestionHeader({ role }: { role: "contributor" | "curator" }) {
  const { currentUser, backendOnline } = useIngestion();
  const who = role === "curator" ? "Curator" : `Contributor · ${currentUser}`;

  return (
    <Header
      status={
        <>
          <StatusDot
            tone={backendOnline ? "ok" : "down"}
            label={backendOnline ? "Ingestion live" : "Ingestion offline"}
            title={backendOnline ? "Ingestion service reachable" : "Ingestion service offline"}
          />
          <StatusDot tone="idle" label={who} />
        </>
      }
    />
  );
}
