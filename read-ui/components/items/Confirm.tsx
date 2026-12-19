"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** What deleting does, said wherever a person deletes. */
export const DELETING =
  "It leaves answers, search, the Map and every list at once. Only admins can still open it, and an admin can restore it.";

/** Asks before a deletion or an erase: names the item and says what happens. Focus goes to Cancel, the safe choice. */
export function Confirm({ title, children, action, busy, onConfirm, onCancel, className = "" }: {
  title: string;
  children: ReactNode;
  action: string;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  className?: string;
}) {
  const cancel = useRef<HTMLButtonElement>(null);
  const label = useId();
  useEffect(() => cancel.current?.focus(), []);
  return (
    <div role="group" aria-labelledby={label} className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter} ${className}`}
      onKeyDown={(e) => e.key === "Escape" && onCancel()}>
      <strong id={label}>{title}</strong>
      <p>{children}</p>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.danger}`} disabled={busy} onClick={onConfirm}>{action}</button>
        <button type="button" ref={cancel} className={s.btn} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}
