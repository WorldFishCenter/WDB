/**
 * How the contribution states (docs/ingestion-pipeline-design.md §1.3) read to a person: a label
 * for the history, the board stage each state sits in, and the four-step journey.
 */
import type { WorkflowState } from "./types";

export const STATE_LABEL: Record<WorkflowState, string> = {
  SUBMITTED: "Added",
  DRAFTED: "Note drafted",
  UNDER_REVIEW: "Being checked",
  PENDING: "Sent to the curators",
  QUEUED: "Signed off",
  BUILT: "Built",
  LIVE: "Live",
  REJECTED: "Sent back",
};

/** The four stages a person sees on the board, left to right. */
export type Stage = "yours" | "curators" | "publishing" | "live";

export const STAGE_OF: Record<WorkflowState, Stage> = {
  SUBMITTED: "yours",
  DRAFTED: "yours",
  UNDER_REVIEW: "yours",
  REJECTED: "yours",
  PENDING: "curators",
  QUEUED: "publishing",
  BUILT: "publishing",
  LIVE: "live",
};

/** The journey in plain words, and how far along it a state is (4 = all done). */
export const JOURNEY = ["Added", "Note checked", "Curator sign-off", "Live"] as const;

export function journeyStep(state: WorkflowState): number {
  return { SUBMITTED: 0, DRAFTED: 1, UNDER_REVIEW: 1, REJECTED: 1, PENDING: 2, QUEUED: 3, BUILT: 3, LIVE: 4 }[state];
}
