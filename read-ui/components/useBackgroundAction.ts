"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { runBackgroundTask } from "@/lib/tasksStore";
import { useTasks } from "./useAppState";

/**
 * Mount-safe runner for page actions backed by `tasksStore`.
 * Fixes two failure modes of ad-hoc `useEffect(..., [taskRunning])` glue:
 * 1. Never fires a redundant GET mid-mutation (`false → true`) or double-reloads after `run()`.
 * 2. If the user navigated away and returned while a task was running, reloads once when it settles.
 * 3. Guards all local state updates (`busy`, `error`) against unmounted pages.
 */
export function useBackgroundAction(
  taskKey: string,
  href: string,
  onReload: () => Promise<unknown>,
) {
  const tasks = useTasks();
  const taskRunning = tasks[taskKey]?.state === "running";
  const [localBusy, setLocalBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const mounted = useRef(true);
  const ownRun = useRef(false);
  const prevRunning = useRef(taskRunning);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  const reload = useCallback(async () => {
    try {
      await onReload();
    } catch (e) {
      if (mounted.current) setError((e as Error).message);
    }
  }, [onReload]);

  // Only reload on a `true → false` transition initiated outside this mount (navigated away & back).
  useEffect(() => {
    const wasRunning = prevRunning.current;
    prevRunning.current = taskRunning;
    if (wasRunning && !taskRunning && !ownRun.current) {
      void reload();
    }
  }, [taskRunning, reload]);

  const run = useCallback(
    async (
      work: () => Promise<unknown>,
      options?: { label?: string; doneLabel?: string; after?: () => Promise<unknown> },
    ) => {
      const label = options?.label ?? "Working…";
      const after = options?.after ?? reload;
      ownRun.current = true;
      if (mounted.current) {
        setLocalBusy(true);
        setError(null);
      }
      try {
        await runBackgroundTask(taskKey, label, href, work, options?.doneLabel);
        await after();
      } catch (e) {
        if (mounted.current) setError((e as Error).message);
      } finally {
        ownRun.current = false;
        if (mounted.current) setLocalBusy(false);
      }
    },
    [taskKey, href, reload],
  );

  return { busy: localBusy || taskRunning, error, setError, reload, run };
}

/** Debounced async query hook: fires immediately on mount, then debounces subsequent keystrokes. */
export function useDebouncedQuery<T>(
  query: string,
  fetchFn: (q: string) => Promise<T>,
  initial: T,
  delayMs = 200,
): T {
  const [data, setData] = useState<T>(initial);
  const first = useRef(true);
  const fnRef = useRef(fetchFn);

  useEffect(() => {
    fnRef.current = fetchFn;
  }, [fetchFn]);

  useEffect(() => {
    let live = true;
    const wait = first.current ? 0 : delayMs;
    first.current = false;
    const timer = setTimeout(() => {
      fnRef.current(query).then(
        (res) => { if (live) setData(res); },
        () => { if (live) setData(initial); },
      );
    }, wait);
    return () => {
      live = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, delayMs]);

  return data;
}
