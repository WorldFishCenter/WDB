/**
 * Typed client for the ingestion workflow (`wdb_ingest`), via the same-origin `/api/ingest/*`
 * proxy. The proxy attaches the signed-in user's Clerk session; the server takes identity and role
 * from it and enforces the two-stage gate against them.
 */

import type { DraftedNote, Provenance, Submission, SubmissionInput } from "./types";

export type Role = "contributor" | "curator";

/** The build orchestrator's status (tracked handoff to the pinned /graphify build). */
export interface BuildState {
  status: "IDLE" | "AWAITING_BUILD" | "DONE" | "FAILED";
  command?: string;
  model?: string;
  message?: string;
  handed_off_ids?: string[];
}

export interface IngestConfigResponse {
  initiatives: string[];
  pinned_model: string;
  pinned_build_command: string;
}

const BASE = "/api/ingest";

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (body?.error) detail = body.error;
    } catch {
      /* non-JSON */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function getConfig(): Promise<IngestConfigResponse> {
  return json(await fetch(`${BASE}/config`, { cache: "no-store" }));
}

export async function previewNote(note: DraftedNote, provenance: Provenance): Promise<string> {
  const data = await json<{ markdown: string }>(
    await fetch(`${BASE}/preview`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ note, provenance }),
    }),
  );
  return data.markdown;
}

export async function listSubmissions(): Promise<Submission[]> {
  return json(await fetch(`${BASE}/submissions`, { cache: "no-store" }));
}

export async function submit(input: SubmissionInput, bytes: Blob): Promise<Submission> {
  const q = new URLSearchParams({
    filename: input.filename,
    format: input.format,
    initiative: input.initiative,
    size_label: input.sizeLabel,
    author: input.author ?? "",
    source_url: input.source_url ?? "",
  });
  return json(
    await fetch(`${BASE}/submit?${q.toString()}`, {
      method: "POST",
      headers: { "content-type": "application/octet-stream" },
      body: bytes,
    }),
  );
}

const action = (verb: string) => async (id: string): Promise<Submission> =>
  json(await fetch(`${BASE}/submissions/${id}/${verb}`, { method: "POST" }));

export const openForReview = action("open-review");
export const approve = action("approve");
export const resubmit = action("resubmit");
export const curatorApprove = action("curator-approve");

export async function reject(id: string, reason: string): Promise<Submission> {
  return json(
    await fetch(`${BASE}/submissions/${id}/reject`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ reason }),
    }),
  );
}

export async function editDraft(id: string, draft: DraftedNote): Promise<Submission> {
  return json(
    await fetch(`${BASE}/submissions/${id}/draft`, {
      method: "PATCH",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(draft),
    }),
  );
}

export async function build(): Promise<BuildState> {
  return json(await fetch(`${BASE}/build`, { method: "POST" }));
}

/**
 * Read the build status. The server publishes handed-off contributions only on a CURATOR's poll —
 * a contributor's poll is a pure read.
 */
export async function buildStatus(): Promise<BuildState> {
  return json(await fetch(`${BASE}/build/status`, { cache: "no-store" }));
}

export async function confirmBuild(): Promise<BuildState> {
  return json(await fetch(`${BASE}/build/confirm`, { method: "POST" }));
}
