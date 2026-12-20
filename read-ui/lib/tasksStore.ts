/**
 * Module-level tracker for background operations outside Ask and Add (Review approvals,
 * Duplicate merges, Item version uploads and state moves) so they survive page switches
 * and surface status/errors across the app.
 */

export interface BackgroundTask {
  key: string;
  label: string;
  href: string;
  state: "running" | "done" | "error";
  detail?: string;
}

const listeners = new Set<() => void>();
let tasks: Record<string, BackgroundTask> = {};

function emit() {
  listeners.forEach((l) => l());
}

export function subscribeTasks(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getTasksSnapshot(): Record<string, BackgroundTask> {
  return tasks;
}

export function resetTasksStore() {
  tasks = {};
  emit();
}

export function dismissTask(key: string) {
  if (!(key in tasks)) return;
  const next = { ...tasks };
  delete next[key];
  tasks = next;
  emit();
}

export function onTasksPathChange(pathname: string) {
  let changed = false;
  const next: Record<string, BackgroundTask> = {};
  for (const [k, t] of Object.entries(tasks)) {
    if (t.state === "done" && t.href === pathname) {
      changed = true;
      continue;
    }
    next[k] = t;
  }
  if (changed) {
    tasks = next;
    emit();
  }
}

/** Run an async operation in the module-level store so navigating away never drops its outcome. */
export async function runBackgroundTask<T>(
  key: string,
  label: string,
  href: string,
  work: () => Promise<T>,
  doneLabel?: string,
): Promise<T> {
  tasks = { ...tasks, [key]: { key, label, href, state: "running" } };
  emit();
  try {
    const result = await work();
    const onPage = typeof window !== "undefined" && window.location.pathname === href;
    if (onPage || !doneLabel) {
      const next = { ...tasks };
      delete next[key];
      tasks = next;
    } else {
      tasks = { ...tasks, [key]: { key, label: doneLabel, href, state: "done" } };
    }
    emit();
    return result;
  } catch (e) {
    const detail = e instanceof Error ? e.message : String(e);
    const onPage = typeof window !== "undefined" && window.location.pathname === href;
    if (onPage) {
      const next = { ...tasks };
      delete next[key];
      tasks = next;
    } else {
      tasks = { ...tasks, [key]: { key, label: `${label.replace(/…$/, "")} failed`, href, state: "error", detail } };
    }
    emit();
    throw e;
  }
}
