"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import { BrandMark } from "@/components/BrandMark";
import { Icon } from "@/components/Icon";
import type { ConversationSummary } from "@/lib/conversations";
import { NEW, useChat } from "./ChatProvider";
import c from "./chat.module.scss";

const DAY = 86_400_000;

/** Today, the previous seven days, then everything older: the groups people scan a history by. */
function groups(list: ConversationSummary[]): [string, ConversationSummary[]][] {
  const today = new Date().setHours(0, 0, 0, 0);
  const named: [string, (t: number) => boolean][] = [
    ["Today", (t) => t >= today],
    ["Previous 7 days", (t) => t >= today - 7 * DAY && t < today],
    ["Older", (t) => t < today - 7 * DAY],
  ];
  return named
    .map(([name, test]) => [name, list.filter((x) => test(new Date(x.created).getTime()))] as [string, ConversationSummary[]])
    .filter(([, rows]) => rows.length > 0);
}

/**
 * The person's conversations, newest first; only they see them. On wide screens it sits beside the
 * thread; below 1400px it is a drawer opened from the thread bar.
 */
export function Sidebar() {
  const { list, listError, pending, drawer, setDrawer } = useChat();
  const pathname = usePathname();
  const first = useRef<HTMLAnchorElement>(null);

  useEffect(() => {
    if (!drawer) return;
    first.current?.focus();
    const close = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [drawer, setDrawer]);

  return (
    <>
      {drawer && <div className={c.scrim} onClick={() => setDrawer(false)} aria-hidden />}
      <nav className={`${c.side} ${drawer ? c.sideOpen : ""}`} aria-label="Your conversations">
        <Link ref={first} href="/" className={c.newBtn}>
          <Icon name="plus" size={15} />
          New conversation
        </Link>

        {pending[NEW] && !pending[NEW].done && (
          <p className={c.sideRow} aria-current={pathname === "/" ? "page" : undefined}>
            <span className={c.sideTitle}>{pending[NEW].input.message || "Your draft"}</span>
            <span className={c.sideMeta}>{pending[NEW].error ? "Didn’t go through" : "Answering…"}</span>
          </p>
        )}

        {listError ? (
          <p className={c.sideEmpty} role="alert">
            Your conversations could not be loaded: {listError}
          </p>
        ) : list === null ? (
          <div className={c.sideSkeleton} aria-label="Loading your conversations">
            <span />
            <span />
            <span />
          </div>
        ) : list.length === 0 && !pending[NEW] ? (
          <p className={c.sideEmpty}>
            <BrandMark size={28} className={c.emptyMark} />
            No conversations yet. Your questions and drafts are kept here, for you only.</p>
        ) : (
          groups(list).map(([name, rows]) => (
            <div key={name} className={c.group}>
              <h2 className={c.groupTitle}>{name}</h2>
              <ul>
                {rows.map((x) => {
                  const here = pathname === `/c/${x.id}`;
                  return (
                    <li key={x.id}>
                      <Link href={`/c/${x.id}`} className={c.sideRow} aria-current={here ? "page" : undefined}>
                        {x.draft && (
                          <span className={c.sideDraft} title="Has a draft">
                            <Icon name="doc" size={14} />
                            <span className="wf-sr-only">With a draft: </span>
                          </span>
                        )}
                        <span className={c.sideTitle}>{x.title || "Untitled"}</span>
                        {pending[x.id] && (
                          <span className={c.sideMeta}>{pending[x.id].error ? "Didn’t go through" : "Answering…"}</span>
                        )}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))
        )}

        <p className={c.sideFoot}>
          <Icon name="lock" size={14} />
          Private: only you can see your conversations, not even WDB’s admins.
        </p>
      </nav>
    </>
  );
}

