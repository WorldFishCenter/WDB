/**
 * Typed client for the one conversation window (`/conversations` on `wdb_api`, architecture §7.1),
 * through the same `/api/core/*` proxy. The server picks the tools for each message and shows a
 * conversation to its owner only, admins included.
 */

import type { Reply, RouterAnswer } from "./contract";
import { call } from "./items";

export interface Turn {
  message: string;
  asked: RouterAnswer[]; // a question's answer, or what WDB asked the knowledge base for a reply
  reply: Reply | Record<string, never>; // empty when the turn was a question answered as Ask answers it
  brought: string | null; // the draft brought with this message
  at: string;
}

export interface Conversation {
  id: string;
  title: string;
  document: string;
  document_name: string;
  item: string | null; // the idea it is about, if the draft was one
  turns: Turn[];
  created: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created: string;
  turns: number;
  draft: boolean;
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
export const startConversation = async (m: Message) =>
  call<Conversation>("/conversations", { method: "POST", body: await body(m) });
export const addTurn = async (id: string, m: Message) =>
  call<Turn>(`/conversations/${id}/turns`, { method: "POST", body: await body(m) });
export const listConversations = () => call<ConversationSummary[]>("/conversations");
export const getConversation = (id: string) => call<Conversation>(`/conversations/${id}`);
export const deleteConversation = (id: string) => call(`/conversations/${id}`, { method: "DELETE" });
