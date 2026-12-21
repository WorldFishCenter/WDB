/**
 * Typed client for the one conversation window (`/conversations` on `wdb_api`, architecture §7.1),
 * through the same `/api/core/*` proxy. The server picks the tools for each message and shows a
 * conversation to its owner only, admins included.
 */

import type { Reply, RouterAnswer } from "./contract";
import { cachedQuery, call, callBlob } from "./coreClient";

/** The owner's rating of one turn (T47): the one part of a conversation an admin then reads. */
export interface Feedback {
  rating: "up" | "down";
  reason: string;
  at: string;
  scorecard: boolean; // an admin flagged it to add to the scorecard
}

export interface TurnCost {
  usd: number;
  in_tok: number;
  out_tok: number;
  cache_write: number;
  cache_read: number;
  calls: number;
}

export interface Turn {
  message: string;
  asked: RouterAnswer[]; // a question's answer, or what WDB asked the knowledge base for a reply
  reply: Reply | Record<string, never>; // empty when the turn was a question answered as Ask answers it
  brought: string | null; // the draft brought with this message
  at: string;
  feedback: Feedback | null;
  cost?: TurnCost | null;
}

export interface Conversation {
  id: string;
  title: string;
  document: string;
  document_name: string;
  item: string | null; // the idea it is about, if the draft was one
  turns: Turn[];
  created: string;
  pinned: boolean;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created: string;
  turns: number;
  draft: boolean;
  pinned: boolean;
}

/** A draft brought into a conversation: pasted text, a file, or an idea from its page. */
export type Draft = { kind: "text"; text: string } | { kind: "file"; file: File } | { kind: "item"; id: string; title: string };

export interface Message {
  message: string;
  draft: Draft | null;
}

export const MAX_FILE = 20 * 1024 * 1024;
export const MAX_DOCUMENT = 200_000;
export const ACCEPT = ".pdf,.docx,.md,.markdown,.txt";
// What a draft brought without a message asks; the server's wording (wdb_answer.consult.OPENING).
export const OPENING =
  "What does the knowledge base already hold on this: work done before and what happened, and what could I build on?";

export const isReply = (t: Turn): t is Turn & { reply: Reply } => "parts" in t.reply;

/** What is wrong with a draft before it is sent, or null. */
export function draftProblem(d: Draft | null): string | null {
  if (d?.kind === "text" && d.text.length > MAX_DOCUMENT)
    return `Longer than ${MAX_DOCUMENT.toLocaleString("en")} characters: bring the part you want to talk about.`;
  if (d?.kind === "file" && d.file.size > MAX_FILE)
    return "The file is larger than 20 MB: bring the part you want to talk about.";
  return null;
}

async function base64(file: File): Promise<string> {
  const url = await new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result as string);
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
  return url.slice(url.indexOf(",") + 1);
}

async function body({ message, draft }: Message): Promise<Record<string, string>> {
  if (!draft) return { message };
  if (draft.kind === "text") return { message, text: draft.text };
  if (draft.kind === "item") return { message, item: draft.id };
  return { message, file_name: draft.file.name, file_data: await base64(draft.file) };
}

/** Start a conversation; it comes back with its first reply. */
export const startConversation = async (m: Message, signal?: AbortSignal) => {
  const payload = await body(m);
  if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
  return call<Conversation>("/conversations", { method: "POST", body: payload, signal, invalidates: ["conversations"] });
};
export const addTurn = async (id: string, m: Message, signal?: AbortSignal) => {
  const payload = await body(m);
  if (signal?.aborted) throw new DOMException("Aborted", "AbortError");
  return call<Turn>(`/conversations/${id}/turns`, { method: "POST", body: payload, signal, invalidates: ["conversations"] });
};
/** The reader's conversations, pinned first; `q` keeps those whose title or messages hold every word. */
export const conversationsQuery = (q = "") =>
  cachedQuery<ConversationSummary[]>(`/conversations${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`, "conversations");
export const listConversations = (q = "") => conversationsQuery(q).fetch();
export const conversationQuery = (id: string) => cachedQuery<Conversation>(`/conversations/${id}`, "conversations");
export const getConversation = (id: string) => conversationQuery(id).fetch();
export const deleteConversation = (id: string) =>
  call(`/conversations/${id}`, { method: "DELETE", invalidates: ["conversations", "admin"] });
export const editConversation = (id: string, fields: { title?: string; pinned?: boolean }) =>
  call<Conversation>(`/conversations/${id}`, { method: "PATCH", body: fields, invalidates: ["conversations"] });

const turnPath = (id: string, n: number) => `/conversations/${id}/turns/${n}`;
export const rateTurn = (id: string, n: number, rating: Feedback["rating"], reason: string) =>
  call<Turn>(`${turnPath(id, n)}/feedback`, {
    method: "POST",
    body: { rating, reason },
    invalidates: ["conversations", "admin"],
  });
export const unrateTurn = (id: string, n: number) =>
  call<Turn>(`${turnPath(id, n)}/feedback`, { method: "DELETE", invalidates: ["conversations", "admin"] });

export type Format = "text" | "markdown" | "docx";
/** One answer or reply with its numbered sources, as the server writes it (`wdb_api.export`). */
export const exportTurn = (id: string, n: number, format: Format): Promise<Blob> =>
  callBlob(`${turnPath(id, n)}/export?format=${format}`);

/** A file name from the entry's heading: its first words, safe on every system. */
export function downloadName(heading: string, format: "markdown" | "docx"): string {
  const words = heading.replace(/[^\p{L}\p{N}]+/gu, " ").trim().split(" ").slice(0, 8).join(" ");
  return `${words || "WDB answer"}.${format === "docx" ? "docx" : "md"}`;
}

const DAY = 86_400_000;

/** Pinned, then today, the previous seven days and everything older: the groups people scan a history by. */
export function groups(list: ConversationSummary[], now = Date.now()): [string, ConversationSummary[]][] {
  const today = new Date(now).setHours(0, 0, 0, 0);
  const named: [string, (x: ConversationSummary, t: number) => boolean][] = [
    ["Pinned", (x) => x.pinned],
    ["Today", (x, t) => !x.pinned && t >= today],
    ["Previous 7 days", (x, t) => !x.pinned && t >= today - 7 * DAY && t < today],
    ["Older", (x, t) => !x.pinned && t < today - 7 * DAY],
  ];
  return named
    .map(([name, test]) => [name, list.filter((x) => test(x, new Date(x.created).getTime()))] as [string, ConversationSummary[]])
    .filter(([, rows]) => rows.length > 0);
}

/** Sum tracked LLM costs across a conversation's turns, or null when none recorded cost. */
export function conversationCost(turns: Pick<Turn, "cost">[]): TurnCost | null {
  let seen = false;
  const total: TurnCost = { usd: 0, in_tok: 0, out_tok: 0, cache_write: 0, cache_read: 0, calls: 0 };
  for (const t of turns) {
    if (!t.cost) continue;
    seen = true;
    total.usd += t.cost.usd;
    total.in_tok += t.cost.in_tok;
    total.out_tok += t.cost.out_tok;
    total.cache_write += t.cost.cache_write;
    total.cache_read += t.cost.cache_read;
    total.calls += t.cost.calls;
  }
  return seen ? total : null;
}

/** Compact USD display: cents when >= $0.01, finer precision for sub-cent turns. */
export function formatCost(usd: number): string {
  if (usd <= 0) return "$0.00";
  if (usd < 0.001) return `$${usd.toFixed(4)}`;
  if (usd < 0.01) return `$${usd.toFixed(3)}`;
  return `$${usd.toFixed(2)}`;
}

/** Plain-words breakdown for a cost tooltip: calls and input/output tokens. */
export function costDetail(cost: TurnCost): string {
  const input = cost.in_tok + cost.cache_write + cost.cache_read;
  const parts = [`$${cost.usd.toFixed(4)}`];
  if (cost.calls) parts.push(`${cost.calls} ${cost.calls === 1 ? "call" : "calls"}`);
  if (input || cost.out_tok) {
    parts.push(`${input.toLocaleString("en")} in / ${cost.out_tok.toLocaleString("en")} out tokens`);
  }
  return parts.join(" · ");
}
