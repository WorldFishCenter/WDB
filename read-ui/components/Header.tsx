"use client";

import Link from "next/link";
import { UserButton, useUser } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { adminCounts, lastSeen, onMutation, type AdminCounts } from "@/lib/items";
import { BrandMark } from "./BrandMark";
import { useChatOptional } from "./chat/ChatProvider";
import { Icon } from "./Icon";
import { useAddQueueOptional } from "./items/AddQueueProvider";
import { SearchPalette } from "./search/SearchPalette";
import { ThemeMenu } from "./ThemeMenu";
import styles from "./header.module.scss";

export interface Health {
  ok: boolean;
  target: string;
  backend?: "live" | "replay";
  reranker_loaded?: boolean;
}

const NAV = [
  { href: "/", label: "Ask" },
  { href: "/library", label: "Library" },
  { href: "/map", label: "Map" },
  { href: "/overview", label: "Overview" },
  { href: "/add", label: "Add" },
];
// One menu, so the bar fits a laptop as more admin pages come.
const ADMIN = [
  { href: "/review", label: "Review" },
  { href: "/feedback", label: "Feedback" },
  { href: "/duplicates", label: "Duplicates" },
];
const ABOUT = { href: "/about", label: "About" };

/**
 * The one app bar for every view: the product name, where you can go, and — in plain words — the
 * state of the service, checked here so every view shows it. `health` fixes it (the offline
 * preview); `status` lets a view replace the read-API status with its own.
 */
export function Header({ health, status }: { health?: Health | null; status?: React.ReactNode }) {
  const pathname = usePathname();
  const [checked, setChecked] = useState<Health | null>(null);

  useEffect(() => {
    if (health !== undefined) return;
    fetch("/api/health")
      .then((r) => r.json())
      .then(setChecked)
      .catch(() => setChecked({ ok: false, target: "unknown" }));
  }, [health]);
  const { user } = useUser();
  const admin = user?.publicMetadata?.role === "admin";
  const [searching, setSearching] = useState(false);
  const mac = useSyncExternalStore(() => () => {}, () => /Mac|iPhone|iPad/.test(navigator.userAgent), () => false);
  const chatActive = useChatOptional()?.activeCount ?? 0;
  const addActive = useAddQueueOptional()?.activeCount ?? 0;
  const live = health === undefined;

  // Cmd+K or Ctrl+K opens Search everywhere from any page, and closes it again.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearching((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <header className={styles.bar}>
      <div className={styles.inner}>
        <Link href="/" className={styles.brand} aria-label="WorldFish Digital Brain, home">
          <span className={styles.brandMark} aria-hidden>
            <BrandMark />
          </span>
          <span className={styles.brandText}>WorldFish Digital Brain</span>
          <span className={styles.brandShort} aria-hidden>
            WDB
          </span>
        </Link>

        <nav className={styles.nav} aria-label="Main">
          {NAV.map((n) => (
            <NavLink
              key={n.href}
              {...n}
              pathname={pathname}
              busy={n.href === "/" ? chatActive > 0 : n.href === "/add" ? addActive > 0 : false}
              busyLabel={n.href === "/" ? "Answering in progress" : n.href === "/add" ? "Upload in progress" : undefined}
            />
          ))}
          {admin && <AdminMenu pathname={pathname} enabled={live} />}
          <NavLink {...ABOUT} pathname={pathname} />
        </nav>

        <div className={styles.status}>
          <button type="button" className={styles.search} onClick={() => setSearching(true)}
            aria-label="Search everywhere" aria-keyshortcuts="Meta+K Control+K">
            <Icon name="search" size={16} />
            <span className={styles.searchText}>Search</span>
            <kbd className={styles.searchKey}>{mac ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          {status ?? <ApiStatus health={health !== undefined ? health : checked} />}
          <ThemeMenu />
          <UserButton />
        </div>
      </div>
      <SearchPalette open={searching} onClose={() => setSearching(false)} />
    </header>
  );
}

function NavLink({
  href,
  label,
  pathname,
  busy = false,
  busyLabel,
}: {
  href: string;
  label: string;
  pathname: string;
  busy?: boolean;
  busyLabel?: string;
}) {
  // Ask is the conversation window: a new conversation and every one of the person's.
  const active = href === "/" ? pathname === "/" || pathname.startsWith("/c/") : pathname.startsWith(href);
  return (
    <Link href={href} className={`${styles.navLink} ${active ? styles.navActive : ""}`}
      aria-current={active ? "page" : undefined} title={busy ? busyLabel : undefined}>
      {label}
      {busy && <span className={styles.busyDot} aria-label={busyLabel} />}
    </Link>
  );
}

/**
 * The admin pages as one menu, built as the theme menu is: a native popover (Escape and a click
 * outside close it), opened under its button. It lives in the top layer, so the nav's scrolling
 * never clips it.
 */
function AdminMenu({ pathname, enabled }: { pathname: string; enabled: boolean }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const active = ADMIN.some((n) => pathname.startsWith(n.href));
  const [counts, setCounts] = useState<AdminCounts | null>(() => lastSeen<AdminCounts>("/admin/counts") ?? null);

  useEffect(() => {
    if (!enabled) return;
    let alive = true;
    const fetchCounts = () => {
      adminCounts().then(
        (c) => {
          if (alive) setCounts(c);
        },
        () => {},
      );
    };
    fetchCounts();
    const unsub = onMutation(fetchCounts);
    return () => {
      alive = false;
      unsub();
    };
  }, [enabled, pathname]);

  // If the server is refreshing the duplicates cache in the background, check again shortly.
  useEffect(() => {
    if (!enabled || !counts?.duplicates_stale) return;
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
  }, [enabled, counts?.duplicates_stale]);

  const reviewCount = counts?.review ?? 0;
  const dupCount = counts?.duplicates ?? 0;
  const total = reviewCount + dupCount;
  const badgeFor = (href: string) =>
    href === "/review" ? reviewCount : href === "/duplicates" ? dupCount : 0;

  const place = (e: React.ToggleEvent<HTMLDivElement>) => {
    const at = button.current?.getBoundingClientRect();
    if (e.newState === "open" && at && menu.current) Object.assign(menu.current.style, { left: `${at.left}px`, right: "auto" });
  };
  return (
    <>
      <button ref={button} type="button" popoverTarget={id}
        className={`${styles.navLink} ${styles.navMenuBtn} ${active ? styles.navActive : ""}`}>
        Admin
        {total > 0 && (
          <span className={styles.badge} title={`${reviewCount} to review, ${dupCount} duplicates`}>
            {total > 99 ? "99+" : total}
          </span>
        )}
        <Icon name="chevron" size={14} />
      </button>
      <div ref={menu} id={id} popover="auto" className={styles.menu} aria-label="Admin" onToggle={place}>
        {ADMIN.map((n) => {
          const count = badgeFor(n.href);
          return (
            <Link key={n.href} href={n.href} className={styles.menuItem} onClick={() => menu.current?.hidePopover()}
              aria-current={pathname.startsWith(n.href) ? "page" : undefined}>
              <span>{n.label}</span>
              {count > 0 && <span className={styles.menuBadge}>{count > 99 ? "99+" : count}</span>}
            </Link>
          );
        })}
      </div>
    </>
  );
}

/** Said only when it changes what a reader can expect: a working service needs no badge. */
function ApiStatus({ health }: { health?: Health | null }) {
  if (!health) return null;
  if (!health.ok)
    return <StatusDot tone="down" label="Service offline" title={`Cannot reach ${health.target}`} />;
  if (health.backend === "replay")
    return (
      <StatusDot
        tone="replay"
        label="Recorded answers"
        title="Replay mode: the service answers only questions it has recorded answers for."
      />
    );
  return null;
}

export function StatusDot({
  tone,
  label,
  title,
}: {
  tone: "replay" | "down";
  label: string;
  title?: string;
}) {
  return (
    <span className={styles.statusItem} title={title}>
      <span className={`${styles.dot} ${styles[`dot_${tone}`]}`} aria-hidden />
      <span className={styles.statusLabel}>{label}</span>
    </span>
  );
}
