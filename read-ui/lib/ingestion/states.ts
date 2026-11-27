/**
 * State-machine metadata — how each WorkflowState is labelled, described, and coloured across
 * both ingestion views. Mirrors docs/ingestion-pipeline-design.md §1.3.
 */
import type { WorkflowState } from "./types";

/** Who controls a contribution at a given state — drives the honest "ball is in X's court" copy. */
export type StateOwner = "contributor" | "curator" | "system" | "done";

/** Visual tone, mapped to the existing honesty tokens (no new colours). */
export type StateTone = "neutral" | "active" | "pending" | "queued" | "live" | "rejected";

export interface StateMeta {
  label: string;
  short: string;
  owner: StateOwner;
  tone: StateTone;
}

export const STATE_META: Record<WorkflowState, StateMeta> = {
  SUBMITTED: {
    label: "Submitted",
    short: "Uploaded — provenance stamped; the draft enricher is about to run.",
    owner: "system",
    tone: "neutral",
  },
  DRAFTED: {
    label: "Drafted",
    short: "The enricher produced a companion-note draft ready for review.",
    owner: "contributor",
    tone: "active",
  },
  UNDER_REVIEW: {
    label: "Under review",
    short: "You're reviewing and editing the drafted note before approving it.",
    owner: "contributor",
    tone: "active",
  },
  PENDING: {
    label: "Pending curator",
    short: "Approved by you and handed off — awaiting curator sign-off. Not live.",
    owner: "curator",
    tone: "pending",
  },
  QUEUED: {
    label: "Queued",
    short: "Curator signed off — in the build queue. Appears after the next build.",
    owner: "system",
    tone: "queued",
  },
  BUILT: {
    label: "Built",
    short: "The single-builder build ran and produced the artifacts.",
    owner: "system",
    tone: "queued",
  },
  LIVE: {
    label: "Live",
    short: "Published — the knowledge base and the read UI can see it.",
    owner: "done",
    tone: "live",
  },
  REJECTED: {
    label: "Sent back",
    short: "The curator returned it with a reason — edit and re-submit for review.",
    owner: "contributor",
    tone: "rejected",
  },
};

/** The happy-path pipeline order, used to render the linear progress track (REJECTED is off-path). */
export const PIPELINE_ORDER: WorkflowState[] = [
  "SUBMITTED",
  "DRAFTED",
  "UNDER_REVIEW",
  "PENDING",
  "QUEUED",
  "BUILT",
  "LIVE",
];
