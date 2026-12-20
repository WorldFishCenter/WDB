"use client";

import { useUser } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useRef, useState } from "react";
import { resetAddStore } from "@/lib/addStore";
import { resetChatStore } from "@/lib/chatStore";
import { adminCounts, lastSeen, onMutation, setCurrentUserId, type AdminCounts } from "@/lib/items";
import { onTasksPathChange, resetTasksStore } from "@/lib/tasksStore";
import type { Health } from "./Header";

interface HeaderStatus {
  health: Health | null;
  adminCounts: AdminCounts | null;
}

const Ctx = createContext<HeaderStatus | null>(null);
let cachedHealth: Health | null = null;

export function useHeaderStatusOptional(): HeaderStatus | null {
  return useContext(Ctx);
}

/**
 * Holds top-bar service health, admin notification counts, and active Clerk user tracking at the
 * app root so switching pages does not refetch `/api/health` or `/admin/counts` on every navigation.
 */
export function HeaderStatusProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const preview = pathname.startsWith("/preview");
  const { user, isLoaded } = useUser();
  const userId = isLoaded ? (user?.id ?? null) : undefined;
  const prevUser = useRef<string | null | undefined>(undefined);
  const admin = user?.publicMetadata?.role === "admin";
  const [health, setHealth] = useState<Health | null>(() => cachedHealth);
  const [counts, setCounts] = useState<AdminCounts | null>(() => lastSeen<AdminCounts>("/admin/counts") ?? null);

  // Keep lib/items.ts keyed to the signed-in user id even before window.Clerk hydrates,
  // and clear module-level stores if a different user signs in.
  useEffect(() => {
    if (userId === undefined) return;
    setCurrentUserId(userId);
    if (prevUser.current !== undefined && prevUser.current !== userId) {
      resetChatStore();
      resetAddStore();
      resetTasksStore();
    }
    prevUser.current = userId;
  }, [userId]);

  useEffect(() => {
    onTasksPathChange(pathname);
  }, [pathname]);

  useEffect(() => {
    if (preview || cachedHealth) return;
    let alive = true;
    fetch("/api/health")
      .then((r) => r.json())
      .then((h: Health) => {
        cachedHealth = h;
        if (alive) setHealth(h);
      })
      .catch(() => alive && setHealth({ ok: false, target: "unknown" }));
    return () => {
      alive = false;
    };
  }, [preview]);

  useEffect(() => {
    if (preview || !admin) return;
    let alive = true;
    const load = () => {
      adminCounts().then(
        (c) => {
          if (alive) setCounts(c);
        },
        () => {},
      );
    };
    load();
    const unsub = onMutation(load);
    return () => {
      alive = false;
      unsub();
    };
  }, [preview, admin]);

  // If the server is refreshing the duplicates cache in the background, check again until fresh.
  useEffect(() => {
    if (preview || !admin || !counts?.duplicates_stale) return;
    let alive = true;
    let tries = 0;
    const timer = setInterval(() => {
      tries += 1;
      adminCounts().then(
        (c) => {
          if (!alive) return;
          setCounts(c);
          if (!c.duplicates_stale || tries >= 12) clearInterval(timer);
        },
        () => clearInterval(timer),
      );
    }, 5000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [preview, admin, counts?.duplicates_stale]);

  const value = useMemo(() => ({ health, adminCounts: admin ? counts : null }), [health, admin, counts]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
