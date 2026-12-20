/**
 * Module-level Add queue & form store: survives page switches and any layout/ClerkProvider remount.
 */

import { admit, MAX_BATCH, parseLinks, readable, sendAll, type Status } from "./batch";
import { sha256 } from "./coreClient";
import { addFile, addItem, itemName, type AddInput, type FileSteps, type Item } from "./items";
import { getCurrentPath, navigateTo } from "./navigation";

export type AddChoice = AddInput["kind"];

/** A file or link in the add queue: what it is, and how adding it goes. */
export interface AddEntry {
  key: string;
  name: string;
  send: (share: boolean) => Promise<{ item: Item; new: boolean }>;
  status: Status;
}

export interface AddState {
  kind: AddChoice;
  links: string;
  text: string;
  entries: AddEntry[];
  leftOut: string | null;
  share: boolean;
  submitting: boolean;
  submitError: string | null;
  completedAt: number;
  lastCreated: { id: string; title: string } | null;
}

export const isAddEntryDone = (e: AddEntry) => e.status.state === "added" || e.status.state === "duplicate";
const isDone = isAddEntryDone;
const listeners = new Set<() => void>();

export interface DerivedAddQueue {
  waiting: AddEntry[];
  pasted: string[];
  room: number;
  running: boolean;
  activeCount: number;
  ready: boolean;
  submitLabel: string;
}

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/** Derived queue state and primary button label computed once from the store snapshot. */
export function deriveAddQueue(s: AddState): DerivedAddQueue {
  const waiting = s.entries.filter((e) => e.status.state === "waiting");
  const pasted = parseLinks(s.links);
  const room = MAX_BATCH - s.entries.filter((e) => !isDone(e)).length;
  const running = s.entries.some((e) => e.status.state === "adding");
  const activeCount = s.entries.filter((e) => e.status.state === "adding").length + (s.submitting ? 1 : 0);
  const ready = s.kind === "file" ? waiting.length > 0 : s.kind === "link" ? pasted.length > 0 && room > 0 : s.text.trim() !== "";
  const submitLabel =
    running ? "Adding…"
    : s.kind === "file" && waiting.length ? `Add ${plural(waiting.length, "file")}`
    : s.kind === "link" && pasted.length ? `Add ${plural(Math.min(pasted.length, room), "link")}`
    : s.submitting ? "Adding…" : "Add";
  return { waiting, pasted, room, running, activeCount, ready, submitLabel };
}

function initialState(): AddState {
  return {
    kind: "file",
    links: "",
    text: "",
    entries: [],
    leftOut: null,
    share: false,
    submitting: false,
    submitError: null,
    completedAt: 0,
    lastCreated: null,
  };
}

let state: AddState = initialState();

function setState(updater: (prev: AddState) => AddState) {
  state = updater(state);
  listeners.forEach((l) => l());
}

export function subscribeAdd(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getAddSnapshot(): AddState {
  return state;
}

export function resetAddStore() {
  state = initialState();
  listeners.forEach((l) => l());
}

export function setAddKind(kind: AddChoice) {
  setState((s) => ({ ...s, kind }));
}

export function setAddLinks(links: string) {
  setState((s) => ({ ...s, links }));
}

export function setAddText(text: string) {
  setState((s) => ({ ...s, text }));
}

export function setAddShare(share: boolean) {
  setState((s) => ({ ...s, share }));
}

export function dismissLastCreated() {
  if (!state.lastCreated) return;
  setState((s) => ({ ...s, lastCreated: null }));
}

export function onAddPathChange(pathname: string) {
  if (state.lastCreated && pathname === `/items/${state.lastCreated.id}`) {
    dismissLastCreated();
  }
}

function updateEntry(key: string, status: Status) {
  setState((s) => ({
    ...s,
    entries: s.entries.map((e) => (e.key === key ? { ...e, status } : e)),
  }));
}

export async function sendAddBatch(batch: AddEntry[]): Promise<void> {
  const sh = state.share;
  await sendAll(batch, (e) => e.send(sh), (e, st) => updateEntry(e.key, st));
  setState((s) => ({ ...s, completedAt: Date.now() }));
}

export async function pickAddFiles(files: File[]): Promise<void> {
  const hashed = await Promise.all(files.map(async (f) => ({ f, hash: await sha256(f) })));
  const cur = state.entries;
  const room = MAX_BATCH - cur.filter((e) => !isDone(e)).length;
  const r = admit(cur.map((e) => e.key), room, hashed, (h) => h.hash, (h) => readable(h.f.name));
  setState((s) => ({
    ...s,
    leftOut: r.note,
    entries: [
      ...s.entries,
      ...r.add.map(({ f, hash }): AddEntry => {
        const steps: FileSteps = {}; // kept across retries
        return { key: hash, name: f.name, send: (sh) => addFile(f, sh, steps), status: { state: "waiting" } };
      }),
    ],
  }));
}

export function addLinkBatch(pasted: string[]): string[] {
  const cur = state.entries;
  const room = MAX_BATCH - cur.filter((e) => !isDone(e)).length;
  const r = admit(cur.map((e) => e.key), room, pasted, (u) => u);
  const fresh = r.add.map((url): AddEntry => ({
    key: url,
    name: url,
    send: (sh) => addItem({ kind: "link", share: sh, url }),
    status: { state: "waiting" },
  }));
  setState((s) => ({
    ...s,
    leftOut: r.note,
    links: r.over.join("\n"),
    entries: [...s.entries, ...fresh],
  }));
  if (fresh.length) void sendAddBatch(fresh);
  return r.over;
}

export async function submitAddText(kind: "note" | "idea", text: string): Promise<boolean> {
  setState((s) => ({ ...s, submitting: true, submitError: null }));
  try {
    const { item } = await addItem({ kind, share: state.share, text });
    const onAdd = getCurrentPath() === "/add";
    setState((s) => ({
      ...s,
      submitting: false,
      text: "",
      completedAt: Date.now(),
      lastCreated: onAdd ? null : { id: item.id, title: itemName(item) },
    }));
    if (onAdd) {
      navigateTo(`/items/${item.id}`);
    }
    return true;
  } catch (e) {
    const msg = e instanceof Error ? e.message : String(e);
    setState((s) => ({ ...s, submitting: false, submitError: msg }));
    return false;
  }
}

export function removeAddEntry(key: string) {
  setState((s) => ({ ...s, entries: s.entries.filter((o) => o.key !== key) }));
}

export function clearDoneAddEntries() {
  setState((s) => ({ ...s, entries: s.entries.filter((e) => !isDone(e)) }));
}

/** Submit whatever is currently queued/entered for `state.kind` without caller round-trips. */
export async function submitCurrentAdd(): Promise<boolean> {
  const { waiting, pasted } = deriveAddQueue(state);
  if (state.kind === "file") {
    if (!waiting.length) return false;
    void sendAddBatch(waiting);
    return true;
  }
  if (state.kind === "link") {
    if (!pasted.length) return false;
    addLinkBatch(pasted);
    return true;
  }
  return submitAddText(state.kind, state.text);
}
