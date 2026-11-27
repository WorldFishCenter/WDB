"use client";

import { useEffect, useRef } from "react";
import s from "./ingest.module.scss";

/**
 * A drawer from the right over a scrim: where one contribution is opened (or a file is added)
 * without losing the board behind it. Escape or the scrim closes it; focus moves into it on open
 * and returns to where it was on close.
 */
export function Drawer({
  title,
  meta,
  onClose,
  footer,
  children,
}: {
  title: React.ReactNode;
  meta?: React.ReactNode;
  onClose: () => void;
  footer?: React.ReactNode;
  children: React.ReactNode;
}) {
  const panel = useRef<HTMLDivElement>(null);
  // The board polls and re-renders; the close handler changes identity, the drawer must not refocus.
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close.current();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus?.();
    };
  }, []);

  return (
    <>
      <div className={s.scrim} onClick={onClose} aria-hidden />
      <div
        ref={panel}
        className={s.drawer}
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        tabIndex={-1}
      >
        <header className={s.drawerHead}>
          <h2 id="drawer-title" className={s.drawerTitle}>
            {title}
            {meta && <span className={s.drawerMeta}>{meta}</span>}
          </h2>
          <button type="button" className={`${s.btn} ${s.small}`} onClick={onClose}>
            Close
          </button>
        </header>
        <div className={s.drawerBody}>{children}</div>
        {footer && <footer className={s.drawerFoot}>{footer}</footer>}
      </div>
    </>
  );
}
