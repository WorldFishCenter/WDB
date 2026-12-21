/**
 * Module-level conversation store: lives outside React's component tree so in-flight questions,
 * cached conversations, errors, and "answer ready" notices survive page navigation AND any
 * layout/ClerkProvider remount.
 */

import {
  addTurn,
  conversationQuery,
  conversationsQuery,
  deleteConversation,
  editConversation,
  getConversation,
  listConversations,
  startConversation,
  type Conversation,
  type ConversationSummary,
  type Message,
  type Turn,
} from "./conversations";
import { getCurrentPath, navigateTo } from "./navigation";

/** The key of a conversation that does not exist yet: its first message is on its way. */
export const NEW = "new";

/**
 * A message waiting for its reply, or one that failed (its error set) so the composer gives it back.
 * `done`: the new conversation it started, shown until the address moves to it.
 */
export interface Pending {
  input: Message;
  error: string | null;
  done?: string;
}

/** A conversation that finished answering while the user was viewing another page. */
export interface ReadyNotice {
  id: string;
  title: string;
}

export interface ChatState {
  list: ConversationSummary[] | null;
  listError: string | null;
  cache: Record<string, Conversation>;
  pending: Record<string, Pending>;
  /** A stopped message returned to the composer so the person can edit or resend it. */
  restored: Record<string, Message>;
  ready: ReadyNotice | null;
  announce: string;
  drawer: boolean;
}

type Listener = () => void;
const listeners = new Set<Listener>();
const controllers = new Map<string, AbortController>();
let loadedList = false;

function initialState(): ChatState {
  return {
    list: conversationsQuery().peek() ?? null,
    listError: null,
    cache: {},
    pending: {},
    restored: {},
    ready: null,
    announce: "",
    drawer: false,
  };
}

let state: ChatState = initialState();

function setState(updater: (prev: ChatState) => ChatState) {
  state = updater(state);
  listeners.forEach((l) => l());
}

export function subscribeChat(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function getChatSnapshot(): ChatState {
  return state;
}

export function resetChatStore() {
  for (const ctrl of controllers.values()) ctrl.abort();
  controllers.clear();
  loadedList = false;
  state = initialState();
  listeners.forEach((l) => l());
}

export function setChatDrawer(open: boolean) {
  if (state.drawer === open) return;
  setState((s) => ({ ...s, drawer: open }));
}

export function dismissReady() {
  if (!state.ready) return;
  setState((s) => ({ ...s, ready: null }));
}

export function onChatPathChange(pathname: string) {
  let changed = false;
  let next = state;
  if (next.drawer) {
    next = { ...next, drawer: false };
    changed = true;
  }
  if (next.pending[NEW]?.done && pathname !== "/") {
    const { [NEW]: _shown, ...rest } = next.pending;
    next = { ...next, pending: rest };
    changed = true;
  }
  if (next.ready && pathname === `/c/${next.ready.id}`) {
    next = { ...next, ready: null };
    changed = true;
  }
  if (changed) {
    state = next;
    listeners.forEach((l) => l());
  }
}

export function refreshConversations(): Promise<void> {
  return listConversations().then(
    (l) => setState((s) => ({ ...s, list: l, listError: null })),
    (e: Error) => setState((s) => ({ ...s, listError: e.message })),
  );
}

export function ensureConversationsLoaded() {
  if (loadedList) return;
  loadedList = true;
  void refreshConversations();
}

export async function loadConversation(id: string): Promise<void> {
  const seen = conversationQuery(id).peek();
  if (seen) {
    setState((s) => ({ ...s, cache: { ...s.cache, [id]: seen } }));
  }
  const c = await getConversation(id);
  setState((s) => ({ ...s, cache: { ...s.cache, [id]: c } }));
}

export function stopMessage(id: string | null): void {
  const key = id ?? NEW;
  const ctrl = controllers.get(key);
  if (ctrl) {
    controllers.delete(key);
    ctrl.abort();
  }
  const active = state.pending[key];
  if (!active || active.done) return;
  setState((s) => {
    const { [key]: _stopped, ...restPending } = s.pending;
    return {
      ...s,
      pending: restPending,
      restored: { ...s.restored, [key]: active.input },
      announce: "Stopped answering.",
    };
  });
}

export async function sendMessage(id: string | null, m: Message): Promise<void> {
  const key = id ?? NEW;
  controllers.get(key)?.abort();
  const ctrl = new AbortController();
  controllers.set(key, ctrl);
  const { signal } = ctrl;

  setState((s) => {
    const { [key]: _cleared, ...restRestored } = s.restored;
    return {
      ...s,
      pending: { ...s.pending, [key]: { input: m, error: null } },
      restored: restRestored,
      announce: "",
    };
  });

  try {
    let started: Conversation | null = null;
    let finishedId: string;
    let finishedTitle: string;

    if (id && !m.draft) {
      const turn = await addTurn(id, m, signal);
      if (signal.aborted) return;
      if (turn.brought || !state.cache[id]) {
        const c = await getConversation(id);
        if (signal.aborted) return;
        setState((s) => ({ ...s, cache: { ...s.cache, [id]: c } }));
        finishedTitle = c.title || m.message;
      } else {
        setState((s) =>
          s.cache[id]
            ? { ...s, cache: { ...s.cache, [id]: { ...s.cache[id], turns: [...s.cache[id].turns, turn] } } }
            : s,
        );
        finishedTitle = state.cache[id]?.title || m.message;
      }
      finishedId = id;
    } else {
      const c = id ? (await addTurn(id, m, signal), await getConversation(id)) : await startConversation(m, signal);
      if (signal.aborted) return;
      setState((s) => ({ ...s, cache: { ...s.cache, [c.id]: c } }));
      if (!id) started = c;
      finishedId = c.id;
      finishedTitle = c.title || m.message;
    }

    const currentPath = getCurrentPath();
    if (started && currentPath === "/") {
      // The start page shows the new conversation until the address follows; no flash of the start page.
      setState((s) => ({
        ...s,
        announce: "WDB replied.",
        pending: { ...s.pending, [NEW]: { input: m, error: null, done: started!.id } },
      }));
      navigateTo(`/c/${started.id}`, true);
    } else {
      const onTarget = currentPath === `/c/${finishedId}`;
      setState((s) => {
        const { [key]: _done, ...rest } = s.pending;
        return {
          ...s,
          announce: "WDB replied.",
          pending: rest,
          ready: onTarget ? s.ready : { id: finishedId, title: finishedTitle },
        };
      });
    }
    void refreshConversations();
  } catch (e) {
    if (signal.aborted) return;
    const message = e instanceof Error ? e.message : String(e);
    setState((s) => ({
      ...s,
      pending: { ...s.pending, [key]: { input: m, error: message } },
    }));
  } finally {
    if (controllers.get(key) === ctrl) controllers.delete(key);
  }
}

export async function removeConversation(id: string): Promise<void> {
  controllers.get(id)?.abort();
  controllers.delete(id);
  await deleteConversation(id);
  setState((s) => {
    const nextCache = { ...s.cache };
    delete nextCache[id];
    const nextPending = { ...s.pending };
    delete nextPending[id];
    const nextRestored = { ...s.restored };
    delete nextRestored[id];
    return {
      ...s,
      list: s.list?.filter((c) => c.id !== id) ?? s.list,
      cache: nextCache,
      pending: nextPending,
      restored: nextRestored,
      ready: s.ready?.id === id ? null : s.ready,
    };
  });
  navigateTo("/", false);
}

export async function editConversationFields(
  id: string,
  fields: { title?: string; pinned?: boolean },
): Promise<void> {
  const c = await editConversation(id, fields);
  setState((s) => ({ ...s, cache: { ...s.cache, [id]: c } }));
  void refreshConversations();
}

export function setConversationTurn(id: string, n: number, turn: Turn) {
  setState((s) =>
    s.cache[id]
      ? {
          ...s,
          cache: {
            ...s.cache,
            [id]: { ...s.cache[id], turns: s.cache[id].turns.map((t, i) => (i === n ? turn : t)) },
          },
        }
      : s,
  );
}

/** First active (in-flight) pending conversation key, or null. */
export function activeChatTarget(pending: Record<string, Pending>): { href: string; label: string; error: boolean } | null {
  for (const [k, p] of Object.entries(pending)) {
    if (!p.error && !p.done) {
      return { href: k === NEW ? "/" : `/c/${k}`, label: "Answering…", error: false };
    }
  }
  for (const [k, p] of Object.entries(pending)) {
    if (p.error) {
      return { href: k === NEW ? "/" : `/c/${k}`, label: "Reply didn’t go through", error: true };
    }
  }
  return null;
}
