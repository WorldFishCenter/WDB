"use client";

import { useUser } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { adminCounts, lastSeen, onMutation, type AdminCounts } from "@/lib/items";
import type { Health } from "./Header";

interface HeaderStatus {
  health: Health | null;
  adminCounts: AdminCounts | null;
}

const Ctx = createContext<HeaderStatus | null>(null);

export function useHeaderStatusOptional(): HeaderStatus | null {
  return useContext(Ctx);
}

/**
 * Holds top-bar service health and admin notification counts at the app root so switching pages
 * does not refetch `/api/health` or `/admin/counts` on every navigation.
 */
export function HeaderStatusProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const preview = pathname.startsWith("/preview");
  const { user } = useUser();
  const admin = user?.publicMetadata?.role === "admin";
  const [health, setHealth] = useState<Health | null>(null);
  const [counts, setCounts] = useState<AdminCounts | null>(() => lastSeen<AdminCounts>("/admin/counts") ?? null);

  useEffect(() => {
    if (preview) return;
    let alive = true;
    fetch("/api/health")
      .then((r) => r.json())
      .then((h) => alive && setHealth(h))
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
