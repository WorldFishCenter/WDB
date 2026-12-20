"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { addFile, addItem, sha256, type FileSteps, type Item } from "@/lib/items";
import { admit, MAX_BATCH, readable, sendAll, type Status } from "@/lib/batch";

/** A file or link in the add queue: what it is, and how adding it goes. */
export interface AddEntry {
  key: string;
  name: string;
  send: (share: boolean) => Promise<{ item: Item; new: boolean }>;
  status: Status;
}

const isDone = (e: AddEntry) => e.status.state === "added" || e.status.state === "duplicate";

interface AddQueue {
  entries: AddEntry[];
  leftOut: string | null;
  share: boolean;
  setShare: (share: boolean) => void;
  running: boolean;
  submitting: boolean;
  submitError: string | null;
  activeCount: number;
  completedAt: number;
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
 * Holds in-flight file/link uploads and note/idea submissions at the app root so switching pages
 * never drops an upload queue or triggers a late redirect after leaving /add.
 */
export function AddQueueProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [entries, setEntries] = useState<AddEntry[]>([]);
  const entriesRef = useRef(entries);
  const [leftOut, setLeftOut] = useState<string | null>(null);
  const [share, setShare] = useState(false);
  const shareRef = useRef(share);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [completedAt, setCompletedAt] = useState(0);

  useEffect(() => {
    entriesRef.current = entries;
  }, [entries]);
  useEffect(() => {
    shareRef.current = share;
  }, [share]);

  const running = entries.some((e) => e.status.state === "adding");
  const activeCount = entries.filter((e) => e.status.state === "adding").length + (submitting ? 1 : 0);

  // Warn only on closing/reloading the browser tab while an upload is actively in flight.
  useEffect(() => {
    if (activeCount === 0) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [activeCount]);

  const update = useCallback(
    (key: string, status: Status) => setEntries((es) => es.map((e) => (e.key === key ? { ...e, status } : e))),
    [],
  );

  const send = useCallback(
    async (batch: AddEntry[]) => {
      const sh = shareRef.current;
      await sendAll(batch, (e) => e.send(sh), (e, st) => update(e.key, st));
      setCompletedAt(Date.now());
    },
    [update],
  );

  const pick = useCallback(async (files: File[]) => {
    const hashed = await Promise.all(files.map(async (f) => ({ f, hash: await sha256(f) })));
    const cur = entriesRef.current;
    const room = MAX_BATCH - cur.filter((e) => !isDone(e)).length;
    const r = admit(cur.map((e) => e.key), room, hashed, (h) => h.hash, (h) => readable(h.f.name));
    setLeftOut(r.note);
    setEntries((es) => [
      ...es,
      ...r.add.map(({ f, hash }): AddEntry => {
        const steps: FileSteps = {}; // kept across retries
        return { key: hash, name: f.name, send: (sh) => addFile(f, sh, steps), status: { state: "waiting" } };
      }),
    ]);
  }, []);

  const addLinks = useCallback(
    (pasted: string[]) => {
      const cur = entriesRef.current;
      const room = MAX_BATCH - cur.filter((e) => !isDone(e)).length;
      const r = admit(cur.map((e) => e.key), room, pasted, (u) => u);
      setLeftOut(r.note);
      const fresh = r.add.map((url): AddEntry => ({
        key: url,
        name: url,
        send: (sh) => addItem({ kind: "link", share: sh, url }),
        status: { state: "waiting" },
      }));
      setEntries((es) => [...es, ...fresh]);
      if (fresh.length) void send(fresh);
      return r.over;
    },
    [send],
  );

  const addText = useCallback(
    async (kind: "note" | "idea", text: string) => {
      setSubmitting(true);
      setSubmitError(null);
      try {
        const { item } = await addItem({ kind, share: shareRef.current, text });
        setSubmitting(false);
        setCompletedAt(Date.now());
        if (window.location.pathname === "/add") {
          router.push(`/items/${item.id}`);
        }
        return true;
      } catch (e) {
        setSubmitError((e as Error).message);
        setSubmitting(false);
        return false;
      }
    },
    [router],
  );

  const removeEntry = useCallback((key: string) => {
    setEntries((es) => es.filter((o) => o.key !== key));
  }, []);

  const clearDone = useCallback(() => {
    setEntries((es) => es.filter((e) => !isDone(e)));
  }, []);

  const value = useMemo(
    () => ({
      entries,
      leftOut,
      share,
      setShare,
      running,
      submitting,
      submitError,
      activeCount,
      completedAt,
      pick,
      send,
      addLinks,
      addText,
      removeEntry,
      clearDone,
    }),
    [entries, leftOut, share, running, submitting, submitError, activeCount, completedAt, pick, send, addLinks, addText, removeEntry, clearDone],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
