/**
 * Per-user onboarding & quickstart state (persisted in localStorage per Clerk user id).
 *
 * Keeps onboarding tour-free and non-blocking:
 * - Returning users (who already have conversations) silently skip the first-visit Welcome dialog.
 * - Brand-new users see the Welcome dialog once on `/` and a quiet sidebar checklist that auto-completes
 *   from real actions (asking a question, visiting the Map, opening Cmd+K Search, visiting Add).
 * - Anyone can reopen the Welcome dialog or restore the checklist from the top-bar `?` Help menu.
 */

export type QuickstartStepId = "ask" | "map" | "search" | "add";

export interface QuickstartState {
  userId: string | null;
  hydrated: boolean;
  welcomeSeen: boolean;
  welcomeOpen: boolean;
  checklistDismissed: boolean;
  done: Record<QuickstartStepId, boolean>;
}

interface PersistedQuickstart {
  welcomeSeen: boolean;
  checklistDismissed: boolean;
  done: Record<QuickstartStepId, boolean>;
}

export const QUICKSTART_STEPS: readonly QuickstartStepId[] = ["ask", "map", "search", "add"];
const KEY_PREFIX = "wdb:quickstart:v1:";

const EMPTY_DONE: Record<QuickstartStepId, boolean> = {
  ask: false,
  map: false,
  search: false,
  add: false,
};

const INITIAL: QuickstartState = {
  userId: null,
  hydrated: false,
  welcomeSeen: false,
  welcomeOpen: false,
  checklistDismissed: false,
  done: { ...EMPTY_DONE },
};

const listeners = new Set<() => void>();
let state: QuickstartState = INITIAL;
let pendingPath: string | null = null;

function emit() {
  listeners.forEach((l) => l());
}

function setState(next: QuickstartState) {
  state = next;
  emit();
}

function storage(): Storage | null {
  try {
    return typeof window !== "undefined" ? window.localStorage : null;
  } catch {
    return null;
  }
}

function storageKey(userId: string): string {
  return `${KEY_PREFIX}${userId}`;
}

function readPersisted(userId: string): PersistedQuickstart | null {
  const s = storage();
  if (!s) return null;
  try {
    const raw = s.getItem(storageKey(userId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<PersistedQuickstart>;
    const done = parsed.done ?? ({} as Partial<Record<QuickstartStepId, boolean>>);
    return {
      welcomeSeen: Boolean(parsed.welcomeSeen),
      checklistDismissed: Boolean(parsed.checklistDismissed),
      done: {
        ask: Boolean(done.ask),
        map: Boolean(done.map),
        search: Boolean(done.search),
        add: Boolean(done.add),
      },
    };
  } catch {
    return null;
  }
}

function writePersisted(next: QuickstartState) {
  if (!next.userId) return;
  const s = storage();
  if (!s) return;
  const payload: PersistedQuickstart = {
    welcomeSeen: next.welcomeSeen,
    checklistDismissed: next.checklistDismissed,
    done: next.done,
  };
  try {
    s.setItem(storageKey(next.userId), JSON.stringify(payload));
  } catch {
    // Ignore quota / private-browsing write errors; in-memory state still works for the session.
  }
}

export function subscribeQuickstart(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getQuickstartSnapshot(): QuickstartState {
  return state;
}

/** Load or switch onboarding state when Clerk resolves or changes the signed-in user. */
export function syncQuickstartUser(userId: string | null): void {
  if (!userId) {
    pendingPath = null;
    if (state.userId === null && !state.hydrated) return;
    setState({ ...INITIAL, done: { ...EMPTY_DONE } });
    return;
  }
  if (state.hydrated && state.userId === userId) return;
  const saved = readPersisted(userId);
  const done: Record<QuickstartStepId, boolean> = saved ? { ...saved.done } : { ...EMPTY_DONE };
  let dirty = false;
  if (pendingPath) {
    if (pendingPath.startsWith("/map") && !done.map) {
      done.map = true;
      dirty = true;
    }
    if (pendingPath.startsWith("/add") && !done.add) {
      done.add = true;
      dirty = true;
    }
    pendingPath = null;
  }
  const next: QuickstartState = {
    userId,
    hydrated: true,
    welcomeSeen: saved?.welcomeSeen ?? false,
    welcomeOpen: false,
    checklistDismissed: saved?.checklistDismissed ?? false,
    done,
  };
  if (dirty) writePersisted(next);
  setState(next);
}

/** Mark one interactive quickstart milestone complete (idempotent). */
export function markQuickstartStep(step: QuickstartStepId): void {
  if (!state.hydrated || state.done[step]) return;
  const next: QuickstartState = {
    ...state,
    done: { ...state.done, [step]: true },
  };
  writePersisted(next);
  setState(next);
}

/** Track real navigation milestones as the user moves around WDB. */
export function onQuickstartPathChange(pathname: string): void {
  if (!state.hydrated) {
    pendingPath = pathname;
    return;
  }
  if (pathname.startsWith("/map")) markQuickstartStep("map");
  if (pathname.startsWith("/add")) markQuickstartStep("add");
}

/**
 * Decide whether to auto-open the Welcome dialog on first arrival.
 * Returning users (conversationCount > 0) are silently marked as seen so they are never interrupted.
 */
export function evaluateWelcomeOnLoad(pathname: string, conversationCount: number): void {
  if (!state.hydrated || !state.userId) return;
  if (conversationCount > 0 && !state.done.ask) {
    markQuickstartStep("ask");
  }
  if (state.welcomeSeen || state.welcomeOpen) return;
  if (conversationCount > 0) {
    const next: QuickstartState = { ...state, welcomeSeen: true, welcomeOpen: false };
    writePersisted(next);
    setState(next);
    return;
  }
  if (pathname === "/") {
    setState({ ...state, welcomeOpen: true });
  }
}

export function openWelcome(): void {
  if (state.welcomeOpen) return;
  setState({ ...state, welcomeOpen: true });
}

export function closeWelcome(): void {
  if (!state.welcomeOpen && state.welcomeSeen) return;
  const next: QuickstartState = { ...state, welcomeOpen: false, welcomeSeen: true };
  writePersisted(next);
  setState(next);
}

export function dismissChecklist(): void {
  if (state.checklistDismissed) return;
  const next: QuickstartState = { ...state, checklistDismissed: true };
  writePersisted(next);
  setState(next);
}

export function resetChecklist(): void {
  const next: QuickstartState = {
    ...state,
    checklistDismissed: false,
    done: { ...EMPTY_DONE },
  };
  writePersisted(next);
  setState(next);
}

/** Progress including the pre-checked "Signed in" milestone (1..5 of 5). */
export function checklistProgress(s: QuickstartState): {
  completed: number;
  total: number;
  allDone: boolean;
  visible: boolean;
} {
  const doneCount = QUICKSTART_STEPS.filter((id) => s.done[id]).length;
  const total = QUICKSTART_STEPS.length + 1; // +1 for pre-checked "Signed in"
  const completed = 1 + doneCount;
  const allDone = doneCount === QUICKSTART_STEPS.length;
  return {
    completed,
    total,
    allDone,
    visible: s.hydrated && !s.checklistDismissed && !allDone,
  };
}

/** Dispatch a global request to open the Cmd+K Search palette from anywhere (e.g. checklist). */
export function requestOpenSearch(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("wdb:open-search"));
  }
}

/** Reset module state for offline unit tests. */
export function resetQuickstartForTests(): void {
  state = { ...INITIAL, done: { ...EMPTY_DONE } };
  pendingPath = null;
  listeners.clear();
}
