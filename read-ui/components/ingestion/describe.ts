/**
 * What a contribution's state means for the person looking at it, in plain words: the line on its
 * card and the one sentence at the top of its drawer. Contributors and curators read different
 * sentences about the same state, because what each has to do differs.
 */

import type { Role } from "@/lib/ingestion/api";
import { countGaps } from "@/lib/ingestion/gaps";
import type { Submission } from "@/lib/ingestion/types";
import type { CardStatus } from "./Board";

export function gapsOf(sub: Submission): number {
  return sub.draft ? countGaps(sub.draft) : 0;
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function cardStatus(sub: Submission, role: Role): CardStatus {
  const gaps = gapsOf(sub);
  switch (sub.state) {
    case "SUBMITTED":
      return { text: "Drafting the note…", tone: "plain" };
    case "DRAFTED":
    case "UNDER_REVIEW":
      if (role === "curator") return { text: "The contributor is checking it", tone: "plain" };
      return gaps > 0 ? { text: `${plural(gaps, "gap")} to fill in`, tone: "gap" } : { text: "Ready to send", tone: "plain" };
    case "REJECTED":
      return role === "curator"
        ? { text: "Sent back to the contributor", tone: "plain" }
        : { text: `Sent back: ${sub.rejectionReason ?? "see the reason"}`, tone: "back" };
    case "PENDING":
      if (role === "contributor") return { text: "Waiting for a curator", tone: "plain" };
      return gaps > 0 ? { text: `To review · ${plural(gaps, "gap")} left`, tone: "gap" } : { text: "To review", tone: "plain" };
    case "QUEUED":
      return { text: "Signed off · next graph build", tone: "plain" };
    case "BUILT":
      return { text: "Publishing now", tone: "plain" };
    case "LIVE":
      return { text: "Live", tone: "done" };
  }
}

export function todo(sub: Submission, role: Role): string {
  const gaps = gapsOf(sub);
  const who = sub.provenance.contributor;
  if (role === "contributor") {
    switch (sub.state) {
      case "SUBMITTED":
        return "We’re reading the file and drafting the note that describes it. This takes a few seconds.";
      case "DRAFTED":
      case "UNDER_REVIEW":
        return gaps > 0
          ? `We drafted the note that will sit beside this file. Fill in the ${plural(gaps, "gap")} marked below, correct anything that’s wrong, then send it to the curators.`
          : "We drafted the note that will sit beside this file. Read it, correct anything that’s wrong, then send it to the curators.";
      case "REJECTED":
        return "A curator sent this back. Make the change they asked for, then send it again.";
      case "PENDING":
        return "It’s with the curators. One of them will read the note and sign it off, or send it back to you with a reason.";
      case "QUEUED":
      case "BUILT":
        return "A curator signed it off. It joins the knowledge base at the next graph build.";
      case "LIVE":
        return "It’s live: Ask can now answer from this file.";
    }
  }
  switch (sub.state) {
    case "PENDING":
      return gaps > 0
        ? `Read the note ${who} checked; ${plural(gaps, "part")} ${gaps === 1 ? "was" : "were"} left unfilled. Sign it off to queue it for the next graph build, or send it back with a reason.`
        : `Read the note ${who} checked. Sign it off to queue it for the next graph build, or send it back with a reason.`;
    case "SUBMITTED":
    case "DRAFTED":
    case "UNDER_REVIEW":
      return `${who} is still checking this note. It reaches you once they send it.`;
    case "REJECTED":
      return `You sent this back to ${who}. It returns here when they send it again.`;
    case "QUEUED":
    case "BUILT":
      return "Signed off and written to the knowledge base folder. It goes live at the next graph build.";
    case "LIVE":
      return "Live in the knowledge base.";
  }
}

export function formatWord(format: Submission["format"]): string {
  return { tabular: "Dataset", pdf: "PDF", doc: "Document", video: "Video", image: "Image", url: "Link" }[format];
}

/** "today", "yesterday", "3 days ago", else the date. */
export function when(iso: string | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const days = Math.floor((Date.now() - d.getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function lastMoved(sub: Submission): string {
  return when(sub.history[sub.history.length - 1]?.at ?? sub.provenance.captured_at);
}
