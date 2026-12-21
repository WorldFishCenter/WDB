"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useSyncExternalStore } from "react";
import a from "@/components/answer/answer.module.scss";
import {
  checklistProgress,
  closeWelcome,
  getQuickstartSnapshot,
  requestOpenSearch,
  resetChecklist,
  subscribeQuickstart,
} from "@/lib/quickstartStore";
import { BrandMark } from "../BrandMark";
import { Icon } from "../Icon";
import q from "./quickstart.module.scss";

const ANSWER_SIGNS: { sq?: string; label: string; desc: string }[] = [
  { sq: `${a.sq} ${a.sqDoc}`, label: "Documents", desc: "cited verbatim passages" },
  { sq: `${a.sq} ${a.sqData}`, label: "Data", desc: "SQL & charts from datasets" },
  { sq: `${a.sq} ${a.sqGraph}`, label: "Links", desc: "cross-initiative connections" },
  { sq: `${a.sq} ${a.sqMissing}`, label: "Not in KB", desc: "stated plainly, never guessed" },
  { label: "WDB’s advice", desc: "labelled apart from facts" },
];

/**
 * Single unified Quickstart & Welcome modal (native <dialog>, WAI-ARIA APG compliant).
 * Auto-opens once for brand-new users with zero conversations; opens directly anytime via `?`.
 */
export function WelcomeDialog() {
  const state = useSyncExternalStore(subscribeQuickstart, getQuickstartSnapshot, getQuickstartSnapshot);
  const progress = checklistProgress(state);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const pathname = usePathname();
  const router = useRouter();

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (state.welcomeOpen && !el.open) {
      openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      el.showModal();
    } else if (!state.welcomeOpen && el.open) {
      el.close();
      openerRef.current?.focus();
    }
  }, [state.welcomeOpen]);

  const dismiss = () => closeWelcome();

  const startAsking = () => {
    closeWelcome();
    if (pathname === "/") {
      const box = document.querySelector<HTMLTextAreaElement>("textarea");
      box?.focus();
    } else {
      router.push("/");
    }
  };

  const openSearch = () => {
    closeWelcome();
    requestOpenSearch();
  };

  const showChecklist = () => {
    resetChecklist();
    closeWelcome();
    if (pathname !== "/" && !pathname.startsWith("/c/")) router.push("/");
  };

  return (
    <dialog
      ref={dialogRef}
      className={q.dialog}
      aria-labelledby="wdb-welcome-title"
      aria-describedby="wdb-welcome-lead"
      onCancel={(e) => {
        e.preventDefault();
        dismiss();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) dismiss();
      }}
    >
      <div className={q.dialogBody}>
        <div className={q.dialogHead}>
          <div className={q.dialogBrand}>
            <BrandMark size={24} />
            <h2 id="wdb-welcome-title" className={q.dialogTitle}>
              Quickstart · WorldFish Digital Brain
            </h2>
          </div>
          <button type="button" className={q.closeBtn} onClick={dismiss} aria-label="Close quickstart">
            <Icon name="close" size={16} />
          </button>
        </div>

        <p id="wdb-welcome-lead" className={q.dialogLead}>
          One shared knowledge base across WorldFish’s reports, datasets and projects. Every factual claim cites its
          source, and what the knowledge base does not hold is stated plainly.
        </p>

        <div className={q.areas}>
          <button type="button" className={q.area} onClick={startAsking}>
            <span className={q.areaHead}>
              <span>Ask &amp; think together</span>
              <span className={q.areaMeta}>Ask</span>
            </span>
            <p className={q.areaDesc}>
              Ask factual questions, compute figures from datasets, explore feasibility ideas, or drop in a draft.
            </p>
          </button>

          <button type="button" className={q.area} onClick={openSearch}>
            <span className={q.areaHead}>
              <span>Browse &amp; search</span>
              <span className={q.areaMeta}>Library · ⌘K</span>
            </span>
            <p className={q.areaDesc}>
              Find any report, dataset, repo or note in the Library, or press ⌘K / Ctrl K to search from anywhere.
            </p>
          </button>

          <Link href="/map" className={q.area} onClick={dismiss}>
            <span className={q.areaHead}>
              <span>See how work connects</span>
              <span className={q.areaMeta}>Map · Overview</span>
            </span>
            <p className={q.areaDesc}>
              Explore links between projects, countries and species on the Map, and spot thin coverage in Overview.
            </p>
          </Link>

          <Link href="/add" className={q.area} onClick={dismiss}>
            <span className={q.areaHead}>
              <span>Add what you know</span>
              <span className={q.areaMeta}>Add</span>
            </span>
            <p className={q.areaDesc}>
              Upload files, paste links or write notes and ideas—no folders or labels to choose. WDB connects them.
            </p>
          </Link>
        </div>

        <div className={q.signsBlock}>
          <p className={q.signsTitle}>How to read an answer</p>
          <ul className={q.signs}>
            {ANSWER_SIGNS.map((s) => (
              <li key={s.label}>
                {s.sq && <span className={s.sq} aria-hidden />}
                <strong>{s.label}</strong>
                <span> — {s.desc}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className={q.privacyStrip}>
          <Icon name="lock" size={15} />
          <p>
            <strong>Private by default.</strong> Only you can see your conversations and attached drafts. Items you add
            stay private until you choose to share them with the organisation.
          </p>
        </div>

        <div className={q.dialogFoot}>
          <div className={q.footLeft}>
            <button type="button" className={q.primaryBtn} onClick={startAsking}>
              Start asking
            </button>
            {!progress.visible && (
              <button type="button" className={q.secondaryBtn} onClick={showChecklist}>
                Show checklist
              </button>
            )}
          </div>
          <Link href="/about" className={q.textLink} onClick={dismiss}>
            Full details in About →
          </Link>
        </div>
      </div>
    </dialog>
  );
}
