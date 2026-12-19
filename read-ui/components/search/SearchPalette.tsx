"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { itemName } from "@/lib/items";
import { hits, searchAll, step, type Found, type Group, type Hit } from "@/lib/search";
import m from "./search.module.scss";

const GROUPS: Group[] = ["Items", "Things", "Conversations"];

/**
 * Search everywhere (Cmd+K or Ctrl+K, or the top bar's search box): the items and things the reader
 * may see and their own conversations, in one list the arrow keys move through. A native modal
 * dialog: it keeps the focus inside and Escape closes it.
 */
export function SearchPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [q, setQ] = useState("");
  const [answer, setAnswer] = useState<{ q: string; found: Found } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [active, setActive] = useState(0);

  useEffect(() => {
    const d = dialog.current;
    if (open && !d?.open) d?.showModal();
    if (!open && d?.open) d.close();
  }, [open]);

  useEffect(() => {
    if (!q.trim()) return;
    let live = true;
    const timer = setTimeout(() => searchAll(q).then(
      (found) => { if (live) { setAnswer({ q, found }); setActive(0); setError(null); } },
      (e: Error) => { if (live) setError(e.message); },
    ), 150);
    return () => { live = false; clearTimeout(timer); };
  }, [q]);

  const asked = q.trim() !== "";
  const list = useMemo(() => (asked && answer ? hits(answer.found, answer.q, itemName) : []), [asked, answer]);
  const waiting = asked && answer?.q !== q && !error;

  useEffect(() => {
    document.getElementById(`hit-${active}`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  function go(h: Hit | undefined) {
    if (!h) return;
    onClose();
    router.push(h.href);
  }

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => step(a, e.key === "ArrowDown" ? 1 : -1, list.length));
    } else if (e.key === "Enter") {
      e.preventDefault();
      go(list[active]);
    }
  }

  return (
    // A click on the backdrop (the dialog itself, outside its box) closes it.
    <dialog ref={dialog} className={m.palette} aria-label="Search everywhere" onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className={m.box}>
        <div className={m.field}>
          <Icon name="search" size={18} />
          <input
            type="search"
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={onKey}
            placeholder="Search items, things and your conversations"
            aria-label="Search everywhere"
            role="combobox"
            aria-expanded={list.length > 0}
            aria-controls="search-hits"
            aria-autocomplete="list"
            aria-activedescendant={list[active] ? `hit-${active}` : undefined}
          />
        </div>

        <div id="search-hits" role="listbox" aria-label="Results" className={m.hits}>
          {GROUPS.map((g) => {
            const shown = list.map((h, i) => ({ h, i })).filter(({ h }) => h.group === g);
            return shown.length > 0 && (
              <div key={g} role="group" aria-labelledby={`hits-${g}`}>
                <p id={`hits-${g}`} className={m.group}>{g}</p>
                {shown.map(({ h, i }) => (
                  <div key={h.key} id={`hit-${i}`} role="option" aria-selected={i === active}
                    className={`${m.hit} ${i === active ? m.active : ""} ${h.key === "all" ? m.all : ""}`}
                    onMouseMove={() => setActive(i)} onClick={() => go(h)}>
                    <span className={m.label}>{h.label}</span>
                    {h.detail && <span className={m.detail}>{h.detail}</span>}
                  </div>
                ))}
              </div>
            );
          })}
        </div>

        <p className={m.note} role="status">
          {error ? `The search did not go through: ${error}`
            : !asked ? "The organisation’s items and your own, the things WDB found in them, and your conversations."
            : waiting ? "Searching…"
            : list.length === 0 ? `Nothing you may see matches “${q.trim()}”.`
            : <><kbd>↑</kbd> <kbd>↓</kbd> to move, <kbd>Enter</kbd> to open, <kbd>Esc</kbd> to close</>}
        </p>
      </div>
    </dialog>
  );
}
