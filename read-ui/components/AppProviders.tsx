"use client";

import { useUser } from "@clerk/nextjs";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useSyncExternalStore } from "react";
import { getAddSnapshot, subscribeAdd } from "@/lib/addStore";
import {
  getHeaderStatusSnapshot,
  hasInFlightWork,
  loadHealth,
  onPathChange,
  onUserChange,
  refreshAdminCounts,
  subscribeHeaderStatus,
} from "@/lib/appRuntime";
import { ensureConversationsLoaded } from "@/lib/chatStore";
import { onMutation } from "@/lib/coreClient";
import { setNavigationAdapter } from "@/lib/navigation";
import { getTasksSnapshot, subscribeTasks } from "@/lib/tasksStore";

/**
 * Single effect-only root runtime mount: wires the Next.js router adapter, Clerk user-switch
 * resets, cross-page path updates, health/admin-counts polling, and `beforeunload` protection
 * for all in-flight uploads and background tasks. Zero Context providers.
 */
export function AppProviders({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const pathRef = useRef(pathname);

  const preview = pathname.startsWith("/preview");
  const { user, isLoaded } = useUser();
  const userId = isLoaded ? (user?.id ?? null) : undefined;
  const admin = user?.publicMetadata?.role === "admin";

  const add = useSyncExternalStore(subscribeAdd, getAddSnapshot, getAddSnapshot);
  const tasks = useSyncExternalStore(subscribeTasks, getTasksSnapshot, getTasksSnapshot);
  const status = useSyncExternalStore(subscribeHeaderStatus, getHeaderStatusSnapshot, getHeaderStatusSnapshot);

  useEffect(() => {
    setNavigationAdapter({
      getPath: () => pathRef.current,
      navigate: (href, replace) => {
        if (replace) router.replace(href);
        else router.push(href);
      },
    });
    return () => setNavigationAdapter(null);
  }, [router]);

  useEffect(() => {
    if (userId === undefined) return;
    onUserChange(userId);
  }, [userId]);

  useEffect(() => {
    pathRef.current = pathname;
    onPathChange(pathname);
  }, [pathname]);

  const inChat = pathname === "/" || pathname.startsWith("/c/");
  useEffect(() => {
    if (inChat) ensureConversationsLoaded();
  }, [inChat]);

  // Warn before closing/reloading the tab while any upload or background operation is running.
  const inFlight = hasInFlightWork(add, tasks);
  useEffect(() => {
    if (!inFlight) return;
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [inFlight]);

  useEffect(() => {
    if (preview) return;
    void loadHealth();
  }, [preview]);

  useEffect(() => {
    if (preview || !admin) return;
    void refreshAdminCounts();
    return onMutation(() => {
      void refreshAdminCounts();
    }, ["items", "admin"]);
  }, [preview, admin]);

  // If the server is refreshing the duplicates cache in the background, check again until fresh.
  const stale = status.adminCounts?.duplicates_stale ?? false;
  useEffect(() => {
    if (preview || !admin || !stale) return;
    let alive = true;
    let tries = 0;
    const timer = setInterval(() => {
      tries += 1;
      void refreshAdminCounts().then((c) => {
        if (!alive || !c || !c.duplicates_stale || tries >= 12) clearInterval(timer);
      });
    }, 5000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [preview, admin, stale]);

  return <>{children}</>;
}
