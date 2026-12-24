import { useEffect, useRef, type MouseEvent, type SyntheticEvent } from "react";

/**
 * A native modal <dialog> shown while `open`: closing gives focus back to what opened it, and Escape
 * or a click on the backdrop calls `close`. Spread the result on the <dialog>.
 */
export function useModalDialog(open: boolean, close: () => void) {
  const ref = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) {
      openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      el.showModal();
    } else if (!open && el.open) {
      el.close();
      openerRef.current?.focus();
    }
  }, [open]);

  return {
    ref,
    onCancel: (e: SyntheticEvent<HTMLDialogElement>) => {
      e.preventDefault();
      close();
    },
    onClick: (e: MouseEvent<HTMLDialogElement>) => {
      if (e.target === ref.current) close();
    },
  };
}
