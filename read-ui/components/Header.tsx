"use client";

import Link from "next/link";
import { UserButton, useUser } from "@clerk/nextjs";
import { usePathname } from "next/navigation";
import styles from "./header.module.scss";

export interface Health {
  ok: boolean;
  target: string;
  backend?: "live" | "replay";
  reranker_loaded?: boolean;
}

const NAV = [
  { href: "/", label: "Ask" },
  { href: "/contribute", label: "Contribute" },
  { href: "/curate", label: "Curate", adminOnly: true },
];

/**
 * The one app bar for every view: the product name, where you can go, and — in plain words — the
 * state of the service the view depends on. `center` holds the compact question field on an
 * answer; `status` lets a view replace the read-API status with its own (the ingestion views).
 */
export function Header({
  health,
  onExploreGraph,
  center,
  status,
}: {
  health?: Health | null;
  onExploreGraph?: () => void;
  center?: React.ReactNode;
  status?: React.ReactNode;
}) {
  const pathname = usePathname();
  const { user } = useUser();
  const admin = user?.publicMetadata?.role === "admin";

  return (
    <header className={styles.bar}>
      <div className={styles.inner}>
        <Link href="/" className={styles.brand} aria-label="WorldFish Digital Brain, home">
          <span className={styles.brandMark} aria-hidden>
            <BrandGlyph />
          </span>
          <span className={styles.brandText}>WorldFish Digital Brain</span>
          <span className={styles.brandShort} aria-hidden>
            WDB
          </span>
        </Link>

        <nav className={styles.nav} aria-label="Main">
          {NAV.filter((n) => admin || !n.adminOnly).map((n) => {
            const active = n.href === "/" ? pathname === "/" : pathname.startsWith(n.href);
            return (
              <Link
                key={n.href}
                href={n.href}
                className={`${styles.navLink} ${active ? styles.navActive : ""}`}
                aria-current={active ? "page" : undefined}
              >
                {n.label}
              </Link>
            );
          })}
          {onExploreGraph ? (
            <button type="button" className={styles.navLink} onClick={onExploreGraph}>
              <span className={styles.wide}>Explore the graph</span>
              <span className={styles.narrow}>Graph</span>
            </button>
          ) : (
            <Link href="/?explore=1" className={styles.navLink}>
              <span className={styles.wide}>Explore the graph</span>
              <span className={styles.narrow}>Graph</span>
            </Link>
          )}
        </nav>

        {center && <div className={styles.center}>{center}</div>}

        <div className={styles.status}>
          {status ?? <ApiStatus health={health} />}
          <UserButton />
        </div>
      </div>
    </header>
  );
}

function ApiStatus({ health }: { health?: Health | null }) {
  if (health === undefined) return null;
  if (health === null) return <StatusDot tone="idle" label="Connecting…" />;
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
  return <StatusDot tone="ok" label="Live" title={`Connected to ${health.target}`} />;
}

export function StatusDot({
  tone,
  label,
  title,
}: {
  tone: "ok" | "replay" | "down" | "idle";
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

/** Three linked nodes, the knowledge graph reduced to a mark. */
function BrandGlyph() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden focusable="false">
      <path d="M6.5 17 12 6.5 17.5 17Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <circle cx="12" cy="6.5" r="2.6" fill="var(--wf-doc)" />
      <circle cx="6.5" cy="17" r="2.6" fill="var(--wf-data)" />
      <circle cx="17.5" cy="17" r="2.6" fill="var(--wf-graph)" />
    </svg>
  );
}
