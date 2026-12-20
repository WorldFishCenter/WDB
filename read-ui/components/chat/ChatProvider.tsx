"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import type { Conversation, ConversationSummary, Message, Turn } from "@/lib/conversations";
import {
  activeChatTarget,
  dismissReady,
  editConversationFields,
  ensureConversationsLoaded,
  getChatSnapshot,
  loadConversation,
  NEW,
  onChatPathChange,
  removeConversation,
  sendMessage,
  setChatDrawer,
  setChatNavigator,
  setConversationTurn,
  subscribeChat,
  type Pending,
  type ReadyNotice,
} from "@/lib/chatStore";

export { NEW, type Pending, type ReadyNotice };

interface Chat {
  list: ConversationSummary[] | null;
  listError: string | null;
  cache: Record<string, Conversation>;
  pending: Record<string, Pending>;
  ready: ReadyNotice | null;
  activeCount: number;
  activeTarget: { href: string; label: string; error: boolean } | null;
  announce: string;
  drawer: boolean;
  setDrawer: (open: boolean) => void;
  dismissReady: () => void;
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
 * Thin React bridge over the module-level conversation store (`lib/chatStore`), so in-flight
 * questions, replies, and errors survive page navigation and any provider remount.
 */
export function ChatProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const snap = useSyncExternalStore(subscribeChat, getChatSnapshot, getChatSnapshot);

  useEffect(() => {
    setChatNavigator((href, replace) => {
      if (replace) router.replace(href);
      else router.push(href);
    });
    return () => setChatNavigator(null);
  }, [router]);

  const inChat = pathname === "/" || pathname.startsWith("/c/");
  useEffect(() => {
    if (inChat) ensureConversationsLoaded();
  }, [inChat]);

  useEffect(() => {
    onChatPathChange(pathname);
  }, [pathname]);

  const activeCount = useMemo(
    () => Object.values(snap.pending).filter((p) => !p.error && !p.done).length,
    [snap.pending],
  );
  const activeTarget = useMemo(() => activeChatTarget(snap.pending), [snap.pending]);

  const value = useMemo<Chat>(
    () => ({
      list: snap.list,
      listError: snap.listError,
      cache: snap.cache,
      pending: snap.pending,
      ready: snap.ready,
      activeCount,
      activeTarget,
      announce: snap.announce,
      drawer: snap.drawer,
      setDrawer: setChatDrawer,
      dismissReady,
      load: loadConversation,
      send: sendMessage,
      remove: removeConversation,
      edit: editConversationFields,
      setTurn: setConversationTurn,
    }),
    [snap, activeCount, activeTarget],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
