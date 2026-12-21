/**
 * Deep cross-page runtime module: owns user-switch resets, route-change coordination,
 * service health & admin notification counts, in-flight tab-close detection, and header
 * activity-pill arbitration across chat, add, and background tasks.
 */

import { adminCounts, adminCountsQuery, type AdminCounts } from "./admin";
import { dismissLastCreated, onAddPathChange, resetAddStore, type AddState } from "./addStore";
import { dismissReady, activeChatTarget, onChatPathChange, resetChatStore, type ChatState } from "./chatStore";
import { setSessionUser } from "./coreClient";
import { onQuickstartPathChange, syncQuickstartUser } from "./quickstartStore";
import { dismissTask, onTasksPathChange, resetTasksStore, type BackgroundTask } from "./tasksStore";

export interface Health {
  ok: boolean;
  target: string;
  version?: string;
  web_version?: string;
  backend?: "live" | "replay";
  reranker_loaded?: boolean;
}

export interface HeaderStatusState {
  health: Health | null;
  adminCounts: AdminCounts | null;
}

export interface ActivityPill {
  href: string;
  label: string;
  title?: string;
  running: boolean;
  tone: "normal" | "error";
  onDismiss?: () => void;
}

// ---- Header status (health + admin counts) store ----

const statusListeners = new Set<() => void>();
let healthLoaded = false;
let statusState: HeaderStatusState = {
  health: null,
  adminCounts: adminCountsQuery().peek() ?? null,
};

function setStatus(updater: (prev: HeaderStatusState) => HeaderStatusState) {
  statusState = updater(statusState);
  statusListeners.forEach((l) => l());
}

export function subscribeHeaderStatus(listener: () => void): () => void {
  statusListeners.add(listener);
  return () => {
    statusListeners.delete(listener);
  };
}

export function getHeaderStatusSnapshot(): HeaderStatusState {
  return statusState;
}

export function resetHeaderStatusStore() {
  statusState = { health: statusState.health, adminCounts: null };
  statusListeners.forEach((l) => l());
}

export async function loadHealth(fetchImpl: typeof fetch = globalThis.fetch): Promise<void> {
  if (healthLoaded) return;
  healthLoaded = true;
  try {
    const r = await fetchImpl("/api/health");
    const h = (await r.json()) as Health;
    setStatus((s) => ({ ...s, health: h }));
  } catch {
    setStatus((s) => ({ ...s, health: { ok: false, target: "unknown" } }));
  }
}

export async function refreshAdminCounts(): Promise<AdminCounts | null> {
  try {
    const counts = await adminCounts();
    setStatus((s) => ({ ...s, adminCounts: counts }));
    return counts;
  } catch {
    return null;
  }
}

// ---- Cross-store lifecycle ----

let activeUserId: string | null | undefined = undefined;

/** Update the active Clerk user id; resets every module store when switching to a different user. */
export function onUserChange(userId: string | null): void {
  setSessionUser(userId);
  syncQuickstartUser(userId);
  if (activeUserId !== undefined && activeUserId !== userId) {
    resetChatStore();
    resetAddStore();
    resetTasksStore();
    resetHeaderStatusStore();
  }
  activeUserId = userId;
}

/** Notify all cross-page stores of a route change so completed notices on that page clear cleanly. */
export function onPathChange(pathname: string): void {
  onChatPathChange(pathname);
  onAddPathChange(pathname);
  onTasksPathChange(pathname);
  onQuickstartPathChange(pathname);
}

/** Reset runtime user tracking (for tests). */
export function resetRuntimeForTests(): void {
  activeUserId = undefined;
  healthLoaded = false;
  statusState = { health: null, adminCounts: null };
}

// ---- Derived cross-page projections ----

export function activeChatCount(chat: ChatState): number {
  return Object.values(chat.pending).filter((p) => !p.error && !p.done).length;
}

export function activeAddCount(add: AddState): number {
  return add.entries.filter((e) => e.status.state === "adding").length + (add.submitting ? 1 : 0);
}

/** True whenever an upload, submission, or background operation (including item version uploads) is running. */
export function hasInFlightWork(add: AddState, tasks: Record<string, BackgroundTask>): boolean {
  if (activeAddCount(add) > 0) return true;
  return Object.values(tasks).some((t) => t.state === "running");
}

/** One quiet header indicator for work running, finished, or failed on another page. */
export function selectActivity(
  pathname: string,
  chat: ChatState,
  add: AddState,
  tasks: Record<string, BackgroundTask>,
): ActivityPill | null {
  const target = activeChatTarget(chat.pending);
  const chatRunningCount = activeChatCount(chat);
  if (target && !target.error && pathname !== target.href) {
    return {
      href: target.href,
      label: chatRunningCount > 1 ? `Answering (${chatRunningCount})…` : "Answering…",
      title: "Return to the conversation being answered",
      running: true,
      tone: "normal",
    };
  }
  const addRunningCount = activeAddCount(add);
  if (addRunningCount > 0 && pathname !== "/add") {
    return {
      href: "/add",
      label: addRunningCount > 1 ? `Adding (${addRunningCount})…` : "Adding…",
      title: "Return to your uploads",
      running: true,
      tone: "normal",
    };
  }
  const list = Object.values(tasks);
  const running = list.find((t) => t.state === "running" && t.href !== pathname);
  if (running) {
    return { href: running.href, label: running.label, running: true, tone: "normal" };
  }
  if (chat.ready && pathname !== `/c/${chat.ready.id}`) {
    return {
      href: `/c/${chat.ready.id}`,
      label: "Answer ready",
      title: chat.ready.title,
      running: false,
      tone: "normal",
      onDismiss: dismissReady,
    };
  }
  if (add.lastCreated && pathname !== `/items/${add.lastCreated.id}`) {
    return {
      href: `/items/${add.lastCreated.id}`,
      label: "Item added",
      title: add.lastCreated.title,
      running: false,
      tone: "normal",
      onDismiss: dismissLastCreated,
    };
  }
  const done = list.find((t) => t.state === "done" && t.href !== pathname);
  if (done) {
    return {
      href: done.href,
      label: done.label,
      running: false,
      tone: "normal",
      onDismiss: () => dismissTask(done.key),
    };
  }
  if (target?.error && pathname !== target.href) {
    return {
      href: target.href,
      label: target.label,
      running: false,
      tone: "error",
    };
  }
  const failed = list.find((t) => t.state === "error" && t.href !== pathname);
  if (failed) {
    return {
      href: failed.href,
      label: failed.label,
      title: failed.detail,
      running: false,
      tone: "error",
      onDismiss: () => dismissTask(failed.key),
    };
  }
  return null;
}
