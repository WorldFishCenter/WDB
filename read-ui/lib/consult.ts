/**
 * Typed client for consultations (`/consult` on `wdb_api`, architecture §7.1), through the same
 * `/api/core/*` proxy. The server shows a conversation to its owner only, admins included.
 */

import type { Reply, RouterAnswer } from "./contract";
import { call } from "./items";

export interface Turn {
  message: string;
  asked: RouterAnswer[]; // what WDB asked the knowledge base for this turn
  reply: Reply;
  at: string;
}

export interface Conversation {
  id: string;
  title: string;
  document: string;
  item: string | null; // the idea it is about, if it started from one
  turns: Turn[];
  created: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  created: string;
  turns: number;
}

export const MAX_FILE = 20 * 1024 * 1024;
export const MAX_DOCUMENT = 200_000;

export type StartInput = { title?: string; text: string } | { title?: string; file: File } | { item: string };

async function base64(file: File): Promise<string> {
  const url = await new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result as string);
    r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
  return url.slice(url.indexOf(",") + 1);
}

/** Start a consultation; it comes back with its opening reply. */
export async function startConsult(input: StartInput): Promise<Conversation> {
  if ("file" in input) {
    const { file, title } = input;
    if (file.size > MAX_FILE) throw new Error("The file is larger than 20 MB: bring the part you want to talk about.");
    return call("/consult", { method: "POST", body: { title, file_name: file.name, file_data: await base64(file) } });
  }
  return call("/consult", { method: "POST", body: input });
}

export const listConsults = () => call<ConversationSummary[]>("/consult");
export const getConsult = (id: string) => call<Conversation>(`/consult/${id}`);
export const sendMessage = (id: string, message: string) =>
  call<Turn>(`/consult/${id}/turns`, { method: "POST", body: { message } });
export const deleteConsult = (id: string) => call(`/consult/${id}`, { method: "DELETE" });
