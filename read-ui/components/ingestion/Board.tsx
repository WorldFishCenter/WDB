"use client";

import { useState } from "react";
import type { Submission } from "@/lib/ingestion/types";
import { Icon } from "../Icon";
import s from "./ingest.module.scss";

export interface BoardColumn {
  key: string;
  title: string;
  hint: string;
  empty: string;
  items: Submission[];
  mine?: boolean; // the viewer's own column: headed "Your turn"
  top?: React.ReactNode; // e.g. the maintainer's build handoff
}

export type Tone = "gap" | "back" | "done" | "plain";
export interface CardStatus {
  text: string;
  tone: Tone;
}

const SHOWN = 6;

/** Contributions laid out by stage, left to right; each card opens its contribution. */
export function Board({
  columns,
  openId,
  onOpen,
  status,
  meta,
}: {
  columns: BoardColumn[];
  openId: string | null;
  onOpen: (id: string) => void;
  status: (sub: Submission) => CardStatus;
  meta: (sub: Submission) => string;
}) {
  // The viewer's own column comes first in the page, so reading and keyboard order start where
  // their work is and nothing moves after loading; on wider screens grid placement puts every
  // column back in its stage slot (--c4 in a row of four, --c2/--r2 in a two-by-two grid).
  const ordered = [...columns.filter((c) => c.mine), ...columns.filter((c) => !c.mine)];
  const slot = new Map(columns.map((c, i) => [c.key, i]));

  return (
    <div className={s.board}>
      {ordered.map((col) => {
        const i = slot.get(col.key)!;
        const place = { "--c4": i + 1, "--c2": (i % 2) + 1, "--r2": Math.floor(i / 2) + 1 } as React.CSSProperties;
        return <Column key={col.key} col={col} place={place} openId={openId} onOpen={onOpen} status={status} meta={meta} />;
      })}
    </div>
  );
}

function Column({
  col,
  place,
  openId,
  onOpen,
  status,
  meta,
}: {
  col: BoardColumn;
  place: React.CSSProperties;
  openId: string | null;
  onOpen: (id: string) => void;
  status: (sub: Submission) => CardStatus;
  meta: (sub: Submission) => string;
}) {
  const [all, setAll] = useState(false);
  const items = all ? col.items : col.items.slice(0, SHOWN);

  return (
    <section className={`${s.column} ${col.mine ? s.columnMine : ""}`} style={place} aria-labelledby={`col-${col.key}`}>
      <div className={s.columnHead}>
        <h2 id={`col-${col.key}`} className={s.columnTitle}>
          {col.title}
        </h2>
        {col.mine && <span className={s.yourTurn}>Your turn</span>}
        <span className={s.columnCount}>{col.items.length}</span>
      </div>
      <p className={s.columnHint}>{col.hint}</p>
      {col.top}
      {col.items.length === 0 ? (
        <p className={s.columnEmpty}>{col.empty}</p>
      ) : (
        <ul className={s.cards}>
          {items.map((sub) => {
            const st = status(sub);
            return (
              <li key={sub.id}>
                <button
                  type="button"
                  className={`${s.card} ${openId === sub.id ? s.cardOpen : ""}`}
                  onClick={() => onOpen(sub.id)}
                  aria-haspopup="dialog"
                >
                  <span className={s.cardName} title={sub.filename}>
                    {sub.filename}
                  </span>
                  <span className={s.cardMeta}>{meta(sub)}</span>
                  <span className={`${s.cardStatus} ${TONE[st.tone]}`}>
                    {st.tone === "done" && <Icon name="check" size="1em" />}
                    {st.text}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {col.items.length > SHOWN && (
        <button type="button" className={`${s.textBtn} ${s.showAll}`} onClick={() => setAll((v) => !v)}>
          {all ? "Show fewer" : `Show all ${col.items.length}`}
        </button>
      )}
    </section>
  );
}

const TONE: Record<Tone, string> = { gap: s.statusGap, back: s.statusBack, done: s.statusDone, plain: "" };
