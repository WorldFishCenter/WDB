"use client";

import Link from "next/link";
import { UserButton, useUser } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { getAddSnapshot, subscribeAdd } from "@/lib/addStore";
import type { AdminCounts } from "@/lib/admin";
import { activeAddCount, activeChatCount, selectActivity, type Health } from "@/lib/appRuntime";
import { getChatSnapshot, subscribeChat } from "@/lib/chatStore";
import { evaluateWelcomeOnLoad, markQuickstartStep, openWelcome } from "@/lib/quickstartStore";
import { getTasksSnapshot, subscribeTasks } from "@/lib/tasksStore";
import { APP_VERSION, formatVersion } from "@/lib/version";
import { BrandMark } from "./BrandMark";
import { Icon } from "./Icon";
import { MobileNav } from "./MobileNav";
import { WelcomeDialog } from "./quickstart/WelcomeDialog";
import { SearchPalette } from "./search/SearchPalette";
import { ThemeMenu } from "./ThemeMenu";
import { useHeaderStatus } from "./useAppState";
import styles from "./header.module.scss";

export type { Health };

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

function sectionLabel(pathname: string): string {
  if (pathname === "/" || pathname.startsWith("/c/")) return "Ask";
  if (pathname.startsWith("/library")) return "Library";
  if (pathname.startsWith("/map")) return "Map";
  if (pathname.startsWith("/overview")) return "Overview";
  if (pathname.startsWith("/add")) return "Add";
  if (pathname.startsWith("/review")) return "Review";
  if (pathname.startsWith("/feedback")) return "Feedback";
  if (pathname.startsWith("/duplicates")) return "Duplicates";
  if (pathname.startsWith("/about")) return "About";
  if (pathname.startsWith("/items/")) return "Item";
  return "";
}

/**
 * The one app bar for every view: the product name, where you can go, and — in plain words — the
 * state of the service, checked here so every view shows it. `health` fixes it (the offline
 * preview); `status` lets a view replace the read-API status with its own.
 */
export function Header({ health, status }: { health?: Health | null; status?: React.ReactNode }) {
  const pathname = usePathname();
  const headerStatus = useHeaderStatus();
  const { user } = useUser();
  const admin = user?.publicMetadata?.role === "admin";
  const [searching, setSearching] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const mac = useSyncExternalStore(() => () => {}, () => /Mac|iPhone|iPad/.test(navigator.userAgent), () => false);
  const chat = useSyncExternalStore(subscribeChat, getChatSnapshot, getChatSnapshot);
  const add = useSyncExternalStore(subscribeAdd, getAddSnapshot, getAddSnapshot);
  const tasks = useSyncExternalStore(subscribeTasks, getTasksSnapshot, getTasksSnapshot);
  const chatActive = activeChatCount(chat);
  const addActive = activeAddCount(add);
  const counts = health !== undefined || !admin ? null : headerStatus.adminCounts;
  const adminTotal = (counts?.review ?? 0) + (counts?.duplicates ?? 0);
  const currentHealth = health !== undefined ? health : headerStatus.health;
  const version = formatVersion(APP_VERSION, currentHealth?.version);
  const mobileTitle = sectionLabel(pathname);

  const activity = selectActivity(pathname, chat, add, tasks);

  // Cmd+K or Ctrl+K (or checklist trigger) opens Search everywhere from any page.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearching((o) => {
          if (!o) markQuickstartStep("search");
          return !o;
        });
      }
    };
    const onOpenSearch = () => {
      markQuickstartStep("search");
      setSearching(true);
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("wdb:open-search", onOpenSearch);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("wdb:open-search", onOpenSearch);
    };
  }, []);

  // Auto-open the Welcome dialog once for brand-new users (0 conversations) on Ask.
  const conversationCount = chat.list?.length ?? null;
  useEffect(() => {
    if (health !== undefined || conversationCount === null) return;
    evaluateWelcomeOnLoad(pathname, conversationCount);
  }, [health, pathname, conversationCount]);

  return (
    <>
      <header className={styles.bar}>
      <div className={styles.inner}>
        <div className={styles.brandGroup}>
          <Link href="/" className={styles.brand} aria-label="WorldFish Digital Brain, home">
            <span className={styles.brandMark} aria-hidden>
              <BrandMark />
            </span>
            <span className={styles.brandText}>WorldFish Digital Brain</span>
            <span className={styles.brandShort} aria-hidden>
              WDB
            </span>
          </Link>
          {mobileTitle && <span className={styles.mobilePage}>{mobileTitle}</span>}
          {version.label && (
            <Link
              href="/about#contact"
              className={styles.version}
              title={version.title}
              aria-label={`Version ${APP_VERSION || currentHealth?.version}`}
            >
              {version.label}
            </Link>
          )}
        </div>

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
          {admin && <AdminMenu pathname={pathname} counts={counts} />}
          <NavLink {...ABOUT} pathname={pathname} />
        </nav>

        <div className={styles.status}>
          {activity && (
            <span className={`${styles.activity} ${activity.tone === "error" ? styles.activityError : ""}`}>
              <Link href={activity.href} className={styles.activityLink} title={activity.title}>
                {activity.running && <span className={styles.busyDot} aria-hidden />}
                <span>{activity.label}</span>
              </Link>
              {activity.onDismiss && (
                <button
                  type="button"
                  className={styles.activityClose}
                  aria-label={`Dismiss ${activity.label}`}
                  onClick={activity.onDismiss}
                >
                  <Icon name="close" size={12} />
                </button>
              )}
            </span>
          )}
          <button type="button" className={styles.search} onClick={() => (markQuickstartStep("search"), setSearching(true))}
            aria-label="Search everywhere" aria-keyshortcuts="Meta+K Control+K">
            <Icon name="search" size={16} />
            <span className={styles.searchText}>Search</span>
            <kbd className={styles.searchKey}>{mac ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          {status ?? <ApiStatus health={currentHealth} />}
          <span className={styles.desktopOnly}>
            <button
              type="button"
              className={styles.iconBtn}
              onClick={openWelcome}
              aria-label="Quickstart"
              title="Quickstart"
            >
              <Icon name="help" size={16} />
            </button>
            <ThemeMenu />
          </span>
          <UserButton />
          <button
            type="button"
            className={`${styles.iconBtn} ${styles.mobileMenuBtn}`}
            onClick={() => setNavOpen(true)}
            aria-label="Open navigation"
            aria-expanded={navOpen}
          >
            <Icon name="menu" size={17} />
            {admin && adminTotal > 0 && <span className={styles.mobileMenuDot} aria-hidden />}
          </button>
        </div>
      </div>
      </header>
      <SearchPalette open={searching} onClose={() => setSearching(false)} />
      {health === undefined && <WelcomeDialog />}
      <MobileNav
        open={navOpen}
        onClose={() => setNavOpen(false)}
        pathname={pathname}
        admin={admin}
        counts={counts}
        chatActive={chatActive}
        addActive={addActive}
        versionLabel={version.label}
        versionTitle={version.title}
      />
    </>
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
function AdminMenu({ pathname, counts }: { pathname: string; counts: AdminCounts | null }) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const active = ADMIN.some((n) => pathname.startsWith(n.href));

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
