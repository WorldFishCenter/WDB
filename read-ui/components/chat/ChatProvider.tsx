"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import {
  addTurn,
  deleteConversation,
  editConversation,
  getConversation,
  listConversations,
  startConversation,
  type Conversation,
  type ConversationSummary,
  type Message,
  type Turn,
} from "@/lib/conversations";
import { lastSeen } from "@/lib/items";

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

interface Chat {
  list: ConversationSummary[] | null;
  listError: string | null;
  cache: Record<string, Conversation>;
  pending: Record<string, Pending>;
  activeCount: number;
  announce: string;
  drawer: boolean;
  setDrawer: (open: boolean) => void;
  load: (id: string) => Promise<void>;
  send: (id: string | null, m: Message) => Promise<void>;
  remove: (id: string) => Promise<void>;
  edit: (id: string, fields: { title?: string; pinned?: boolean }) => Promise<void>;
  setTurn: (id: string, n: number, turn: Turn) => void;
}

const Ctx = createContext<Chat | null>(null);

export function useChat(): Chat {
  const chat = useContext(Ctx);
  if (!chat) throw new Error("useChat outside ChatProvider");
  return chat;
}

export function useChatOptional(): Chat | null {
  return useContext(Ctx);
}

/**
 * The window's state, held by the root layout so it outlives every page switch: the side list, the
 * conversations opened, and every message still waiting for WDB (a reply can take minutes, and the
 * person may open another conversation or another page meanwhile).
 */
export function ChatProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [list, setList] = useState<ConversationSummary[] | null>(() => lastSeen<ConversationSummary[]>("/conversations") ?? null);
  const [listError, setListError] = useState<string | null>(null);
  const [cache, setCache] = useState<Record<string, Conversation>>({});
  const [pending, setPending] = useState<Record<string, Pending>>({});
  const [announce, setAnnounce] = useState("");
  const [drawer, setDrawer] = useState(false);

  const refresh = useCallback(
    () => listConversations().then((l) => (setList(l), setListError(null)), (e: Error) => setListError(e.message)),
    [],
  );
  const inChat = pathname === "/" || pathname.startsWith("/c/");
  const loaded = useRef(false);
  useEffect(() => {
    if (!inChat || loaded.current) return;
    loaded.current = true;
    refresh();
  }, [inChat, refresh]);
  // Moving to another conversation closes the drawer (react.dev: adjusting state when a prop changes).
  const [path, setPath] = useState(pathname);
  if (path !== pathname) {
    setPath(pathname);
    setDrawer(false);
    if (pending[NEW]?.done) setPending(({ [NEW]: _shown, ...rest }) => rest);
  }

  const load = useCallback(async (id: string) => {
    const seen = lastSeen<Conversation>(`/conversations/${id}`);
    if (seen) setCache((all) => ({ ...all, [id]: seen }));
    const c = await getConversation(id);
    setCache((all) => ({ ...all, [id]: c }));
  }, []);

  const send = useCallback(
    async (id: string | null, m: Message) => {
      const key = id ?? NEW;
      setPending((p) => ({ ...p, [key]: { input: m, error: null } }));
      setAnnounce("");
      try {
        let started: string | null = null;
        if (id && !m.draft) {
          // The new turn is all that changed: added to what is shown, with no second read of the conversation.
          const turn = await addTurn(id, m);
          if (turn.brought) {
            // WDB read a long message as the conversation's draft: read it again to show the draft.
            const c = await getConversation(id);
            setCache((all) => ({ ...all, [id]: c }));
          } else {
            setCache((all) => (all[id] ? { ...all, [id]: { ...all[id], turns: [...all[id].turns, turn] } } : all));
          }
        } else {
          const c = id ? (await addTurn(id, m), await getConversation(id)) : await startConversation(m);
          setCache((all) => ({ ...all, [c.id]: c }));
          if (!id) started = c.id;
        }
        setAnnounce("WDB replied.");
        if (started && window.location.pathname === "/") {
          // The start page shows the new conversation until the address follows; no flash of the start page.
          setPending((p) => ({ ...p, [NEW]: { input: m, error: null, done: started } }));
          router.replace(`/c/${started}`);
        } else {
          setPending(({ [key]: _done, ...rest }) => rest);
        }
        refresh();
      } catch (e) {
        setPending((p) => ({ ...p, [key]: { input: m, error: (e as Error).message } }));
      }
    },
    [router, refresh],
  );

  const remove = useCallback(
    async (id: string) => {
      await deleteConversation(id);
      setList((l) => l?.filter((c) => c.id !== id) ?? l);
      router.push("/");
    },
    [router],
  );

  /** Rename or pin: the conversation and the side list follow. */
  const edit = useCallback(
    async (id: string, fields: { title?: string; pinned?: boolean }) => {
      const c = await editConversation(id, fields);
      setCache((all) => ({ ...all, [id]: c }));
      refresh();
    },
    [refresh],
  );

  const setTurn = useCallback((id: string, n: number, turn: Turn) => {
    setCache((all) => all[id] ? { ...all, [id]: { ...all[id], turns: all[id].turns.map((t, i) => (i === n ? turn : t)) } } : all);
  }, []);

  const activeCount = useMemo(
    () => Object.values(pending).filter((p) => !p.error && !p.done).length,
    [pending],
  );

  const value = useMemo(
    () => ({ list, listError, cache, pending, activeCount, announce, drawer, setDrawer, load, send, remove, edit, setTurn }),
    [list, listError, cache, pending, activeCount, announce, drawer, load, send, remove, edit, setTurn],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
