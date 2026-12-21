"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";
import {
  checklistProgress,
  dismissChecklist,
  getQuickstartSnapshot,
  requestOpenSearch,
  subscribeQuickstart,
} from "@/lib/quickstartStore";
import { Icon } from "../Icon";
import q from "./quickstart.module.scss";

/**
 * Non-blocking getting-started checklist tucked quietly into the Ask sidebar.
 * Pre-checks "Signed in" for momentum, auto-completes from real actions, and disappears once
 * finished or dismissed.
 */
export function Checklist({ onCloseDrawer }: { onCloseDrawer: () => void }) {
  const state = useSyncExternalStore(subscribeQuickstart, getQuickstartSnapshot, getQuickstartSnapshot);
  const progress = checklistProgress(state);
  if (!progress.visible) return null;

  const focusAsk = () => {
    onCloseDrawer();
    const box = document.querySelector<HTMLTextAreaElement>("textarea");
    box?.focus();
  };

  const openSearch = () => {
    onCloseDrawer();
    requestOpenSearch();
  };

  return (
    <section className={q.checklist} aria-label="Getting started">
      <div className={q.checkHead}>
        <span className={q.checkTitle}>
          Get started{" "}
          <span className={q.checkCount} aria-label={`${progress.completed} of ${progress.total} completed`}>
            {progress.completed}/{progress.total}
          </span>
        </span>
        <button
          type="button"
          className={q.checkDismiss}
          onClick={dismissChecklist}
          aria-label="Dismiss getting-started checklist"
          title="Dismiss"
        >
          <Icon name="close" size={13} />
        </button>
      </div>

      <ul className={q.checkList}>
        <li>
          <span className={`${q.checkRow} ${q.checkRowDone}`}>
            <CheckMark done />
            <span>Signed in to WorldFish</span>
          </span>
        </li>
        <li>
          <button type="button" className={`${q.checkRow} ${state.done.ask ? q.checkRowDone : ""}`} onClick={focusAsk}>
            <CheckMark done={state.done.ask} />
            <span>Ask a question or test an idea</span>
          </button>
        </li>
        <li>
          <Link
            href="/map"
            className={`${q.checkRow} ${state.done.map ? q.checkRowDone : ""}`}
            onClick={onCloseDrawer}
          >
            <CheckMark done={state.done.map} />
            <span>Explore connections on the Map</span>
          </Link>
        </li>
        <li>
          <button
            type="button"
            className={`${q.checkRow} ${state.done.search ? q.checkRowDone : ""}`}
            onClick={openSearch}
          >
            <CheckMark done={state.done.search} />
            <span>Try Search everywhere (⌘K)</span>
          </button>
        </li>
        <li>
          <Link
            href="/add"
            className={`${q.checkRow} ${state.done.add ? q.checkRowDone : ""}`}
            onClick={onCloseDrawer}
          >
            <CheckMark done={state.done.add} />
            <span>See how adding works</span>
          </Link>
        </li>
      </ul>
    </section>
  );
}

function CheckMark({ done }: { done: boolean }) {
  return (
    <span className={`${q.checkMark} ${done ? q.checkMarkDone : ""}`} aria-hidden>
      {done && <Icon name="check" size={10} />}
    </span>
  );
}
