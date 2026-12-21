"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { BrandMark } from "@/components/BrandMark";
import { Icon } from "@/components/Icon";
import { Checklist } from "@/components/quickstart/Checklist";
import { groups, listConversations, type ConversationSummary } from "@/lib/conversations";
import s from "@/components/ingestion/ingest.module.scss";
import { NEW, useChat } from "@/components/useAppState";
import c from "./chat.module.scss";

/** The reader's conversations that hold every word of `q`, asked a moment after the last key. */
function useFound(q: string, list: ConversationSummary[] | null) {
  const [found, setFound] = useState<{ q: string; rows: ConversationSummary[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!q.trim()) return;
    let live = true;
    const timer = setTimeout(() => listConversations(q).then(
      (rows) => live && (setFound({ q, rows }), setError(null)),
      (e: Error) => live && setError(e.message),
    ), 200);
    return () => { live = false; clearTimeout(timer); };
  }, [q, list]); // the list changing (a rename, a pin) asks again
  return { rows: q.trim() ? (found?.rows ?? null) : null, error: q.trim() ? error : null };
}

/**
 * The person's conversations, newest first; only they see them. On wide screens it sits beside the
 * thread; below 1400px it is a drawer opened from the thread bar.
 */
export function Sidebar() {
  const { list: all, listError, pending, drawer, setDrawer } = useChat();
  const pathname = usePathname();
  const first = useRef<HTMLAnchorElement>(null);
  const [q, setQ] = useState("");
  const found = useFound(q, all);
  const searching = q.trim() !== "";
  const list = searching ? found.rows : all;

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
        <div className={c.sideTop}>
          <Link ref={first} href="/" className={c.newBtn} onClick={() => setDrawer(false)}>
            <Icon name="plus" size={15} />
            New conversation
          </Link>
          <button type="button" className={c.sideClose} onClick={() => setDrawer(false)} aria-label="Close conversations">
            <Icon name="close" size={16} />
          </button>
        </div>
        <input
          type="search"
          className={`${s.field} ${s.fieldSans} ${c.sideFind}`}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search your conversations"
          aria-label="Search your conversations"
        />

        {!searching && <Checklist onCloseDrawer={() => setDrawer(false)} />}

        {pending[NEW] && !pending[NEW].done && (
          <Link href="/" className={c.sideRow} aria-current={pathname === "/" ? "page" : undefined} onClick={() => setDrawer(false)}>
            <span className={c.sideTitle}>{pending[NEW].input.message || "Your draft"}</span>
            <span className={c.sideMeta}>{pending[NEW].error ? "Didn’t go through" : "Answering…"}</span>
          </Link>
        )}

        {(searching ? found.error : listError) ? (
          <p className={c.sideEmpty} role="alert">
            Your conversations could not be {searching ? "searched" : "loaded"}: {searching ? found.error : listError}
          </p>
        ) : list === null ? (
          <div className={c.sideSkeleton} aria-label="Loading your conversations">
            <span />
            <span />
            <span />
          </div>
        ) : searching && list.length === 0 ? (
          <p className={c.sideEmpty}>None of your conversations holds “{q.trim()}”.</p>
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
                      <Link href={`/c/${x.id}`} className={c.sideRow} aria-current={here ? "page" : undefined} onClick={() => setDrawer(false)}>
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
          Private: only you can see your conversations. Rate an answer and an admin sees that answer, nothing
          else.
        </p>
      </nav>
    </>
  );
}

