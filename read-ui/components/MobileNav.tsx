"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { AdminCounts } from "@/lib/admin";
import { openWelcome } from "@/lib/quickstartStore";
import { openClaude } from "./ClaudeDialog";
import { applyChoice, readChoice, type ThemeChoice } from "@/lib/theme";
import { BrandMark } from "./BrandMark";
import { Icon } from "./Icon";
import styles from "./header.module.scss";

export const PRIMARY_NAV = [
  { href: "/", label: "Ask" },
  { href: "/library", label: "Library" },
  { href: "/map", label: "Map" },
  { href: "/overview", label: "Overview" },
  { href: "/add", label: "Add" },
] as const;

export const ADMIN_NAV = [
  { href: "/review", label: "Review" },
  { href: "/feedback", label: "Feedback" },
  { href: "/duplicates", label: "Duplicates" },
] as const;

export const ABOUT_NAV = { href: "/about", label: "About" } as const;

export function isCurrentPath(pathname: string, href: string): boolean {
  return href === "/" ? pathname === "/" || pathname.startsWith("/c/") : pathname.startsWith(href);
}

export function adminBadgeFor(counts: AdminCounts | null, href: string): number {
  if (href === "/review") return counts?.review ?? 0;
  if (href === "/duplicates") return counts?.duplicates ?? 0;
  return 0;
}

export function sectionLabel(pathname: string): string {
  for (const item of [...PRIMARY_NAV, ...ADMIN_NAV, ABOUT_NAV]) {
    if (isCurrentPath(pathname, item.href)) return item.label;
  }
  if (pathname.startsWith("/items/")) return "Item";
  return "";
}

const THEMES: { id: ThemeChoice; label: string }[] = [
  { id: "light", label: "Light" },
  { id: "dark", label: "Dark" },
  { id: "system", label: "Auto" },
];

/**
 * Mobile slide-over navigation drawer (≤ 860px): houses primary routes, flat Admin routes with
 * live counts, Help/Quickstart actions, and a segmented theme switcher with zero nested popovers.
 */
export function MobileNav({
  open,
  onClose,
  pathname,
  admin,
  counts,
  chatActive,
  addActive,
  versionLabel,
  versionTitle,
}: {
  open: boolean;
  onClose: () => void;
  pathname: string;
  admin: boolean;
  counts: AdminCounts | null;
  chatActive: number;
  addActive: number;
  versionLabel: string;
  versionTitle: string;
}) {
  const closeRef = useRef<HTMLButtonElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const [theme, setTheme] = useState<ThemeChoice>(() => readChoice());

  useEffect(() => {
    if (!open) return;
    openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    closeRef.current?.focus();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
      openerRef.current?.focus();
    };
  }, [open, onClose]);

  if (!open) return null;

  const isCurrent = (href: string) => isCurrentPath(pathname, href);
  const badgeFor = (href: string) => adminBadgeFor(counts, href);

  const pickTheme = (c: ThemeChoice) => {
    applyChoice(c);
    setTheme(c);
  };

  const reopenWelcome = () => {
    onClose();
    openWelcome();
  };

  return (
    <>
      <div className={styles.drawerScrim} onClick={onClose} aria-hidden />
      <aside className={styles.drawer} role="dialog" aria-modal="true" aria-label="Navigation">
        <div className={styles.drawerHead}>
          <Link href="/" className={styles.brand} onClick={onClose}>
            <span className={styles.brandMark} aria-hidden>
              <BrandMark size={20} />
            </span>
            <span className={styles.drawerBrandText}>WorldFish Digital Brain</span>
          </Link>
          <button
            ref={closeRef}
            type="button"
            className={styles.iconBtn}
            onClick={onClose}
            aria-label="Close navigation"
          >
            <Icon name="close" size={16} />
          </button>
        </div>

        <div className={styles.drawerScroll}>
          <div className={styles.drawerSection}>
            <p className={styles.drawerLabel}>Navigate</p>
            <nav aria-label="Primary navigation">
              {PRIMARY_NAV.map((n) => {
                const active = isCurrent(n.href);
                const busy = n.href === "/" ? chatActive > 0 : n.href === "/add" ? addActive > 0 : false;
                return (
                  <Link
                    key={n.href}
                    href={n.href}
                    className={`${styles.drawerItem} ${active ? styles.drawerItemActive : ""}`}
                    aria-current={active ? "page" : undefined}
                    onClick={onClose}
                  >
                    <span>{n.label}</span>
                    {busy && <span className={styles.busyDot} aria-label="In progress" />}
                  </Link>
                );
              })}
            </nav>
          </div>

          {admin && (
            <div className={styles.drawerSection}>
              <p className={styles.drawerLabel}>Admin</p>
              <nav aria-label="Admin navigation">
                {ADMIN_NAV.map((n) => {
                  const active = isCurrent(n.href);
                  const count = badgeFor(n.href);
                  return (
                    <Link
                      key={n.href}
                      href={n.href}
                      className={`${styles.drawerItem} ${active ? styles.drawerItemActive : ""}`}
                      aria-current={active ? "page" : undefined}
                      onClick={onClose}
                    >
                      <span>{n.label}</span>
                      {count > 0 && <span className={styles.menuBadge}>{count > 99 ? "99+" : count}</span>}
                    </Link>
                  );
                })}
              </nav>
            </div>
          )}

          <div className={styles.drawerSection}>
            <p className={styles.drawerLabel}>Reference</p>
            <nav aria-label="Quickstart and about">
              <button type="button" className={styles.drawerItem} onClick={reopenWelcome}>
                <span>Quickstart</span>
              </button>
              <button type="button" className={styles.drawerItem} onClick={() => (onClose(), openClaude())}>
                <span>Use WDB in Claude</span>
              </button>
              <Link
                href="/about"
                className={`${styles.drawerItem} ${isCurrent("/about") ? styles.drawerItemActive : ""}`}
                aria-current={isCurrent("/about") ? "page" : undefined}
                onClick={onClose}
              >
                <span>About</span>
              </Link>
            </nav>
          </div>
        </div>

        <div className={styles.drawerFoot}>
          <div className={styles.themeSeg} role="group" aria-label="Theme">
            {THEMES.map((t) => (
              <button
                key={t.id}
                type="button"
                className={`${styles.themeSegBtn} ${theme === t.id ? styles.themeSegOn : ""}`}
                aria-pressed={theme === t.id}
                onClick={() => pickTheme(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>
          {versionLabel && (
            <Link href="/about#contact" className={styles.drawerVersion} title={versionTitle} onClick={onClose}>
              {versionLabel}
            </Link>
          )}
        </div>
      </aside>
    </>
  );
}
