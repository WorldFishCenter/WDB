"use client";

import { usePathname, useRouter } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore } from "react";
import {
  addLinkBatch,
  clearDoneAddEntries,
  dismissLastCreated,
  getAddSnapshot,
  onAddPathChange,
  pickAddFiles,
  removeAddEntry,
  sendAddBatch,
  setAddKind,
  setAddLinks,
  setAddNavigator,
  setAddShare,
  setAddText,
  submitAddText,
  subscribeAdd,
  type AddChoice,
  type AddEntry,
} from "@/lib/addStore";

export type { AddChoice, AddEntry };

interface AddQueue {
  kind: AddChoice;
  setKind: (kind: AddChoice) => void;
  links: string;
  setLinks: (links: string) => void;
  text: string;
  setText: (text: string) => void;
  entries: AddEntry[];
  leftOut: string | null;
  share: boolean;
  setShare: (share: boolean) => void;
  running: boolean;
  submitting: boolean;
  submitError: string | null;
  activeCount: number;
  completedAt: number;
  lastCreated: { id: string; title: string } | null;
  dismissLastCreated: () => void;
  pick: (files: File[]) => Promise<void>;
  send: (batch: AddEntry[]) => Promise<void>;
  addLinks: (pasted: string[]) => string[];
  addText: (kind: "note" | "idea", text: string) => Promise<boolean>;
  removeEntry: (key: string) => void;
  clearDone: () => void;
}

const Ctx = createContext<AddQueue | null>(null);

export function useAddQueue(): AddQueue {
  const q = useContext(Ctx);
  if (!q) throw new Error("useAddQueue outside AddQueueProvider");
  return q;
}

export function useAddQueueOptional(): AddQueue | null {
  return useContext(Ctx);
}

/**
 * Thin React bridge over the module-level add store (`lib/addStore`), so in-flight uploads,
 * link batches, and unsent drafts survive page navigation and any provider remount.
 */
export function AddQueueProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const snap = useSyncExternalStore(subscribeAdd, getAddSnapshot, getAddSnapshot);

  useEffect(() => {
    setAddNavigator((href) => router.push(href));
    return () => setAddNavigator(null);
  }, [router]);

  useEffect(() => {
    onAddPathChange(pathname);
  }, [pathname]);

  const running = snap.entries.some((e) => e.status.state === "adding");
  const activeCount = snap.entries.filter((e) => e.status.state === "adding").length + (snap.submitting ? 1 : 0);

  // Warn only on closing/reloading the browser tab while an upload is actively in flight.
  useEffect(() => {
    if (activeCount === 0) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [activeCount]);

  const value = useMemo<AddQueue>(
    () => ({
      kind: snap.kind,
      setKind: setAddKind,
      links: snap.links,
      setLinks: setAddLinks,
      text: snap.text,
      setText: setAddText,
      entries: snap.entries,
      leftOut: snap.leftOut,
      share: snap.share,
      setShare: setAddShare,
      running,
      submitting: snap.submitting,
      submitError: snap.submitError,
      activeCount,
      completedAt: snap.completedAt,
      lastCreated: snap.lastCreated,
      dismissLastCreated,
      pick: pickAddFiles,
      send: sendAddBatch,
      addLinks: addLinkBatch,
      addText: submitAddText,
      removeEntry: removeAddEntry,
      clearDone: clearDoneAddEntries,
    }),
    [snap, running, activeCount],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
