"use client";

import { useEffect, useRef, useState } from "react";
import type { Role } from "@/lib/ingestion/api";
import { useIngestion } from "@/lib/ingestion/store";
import { JOURNEY, STATE_LABEL, journeyStep } from "@/lib/ingestion/states";
import type { Submission } from "@/lib/ingestion/types";
import { Icon } from "../Icon";
import { Drawer } from "./Drawer";
import { NoteForm, useNoteDraft } from "./NoteForm";
import { formatWord, todo, when } from "./describe";
import s from "./ingest.module.scss";

/**
 * One contribution, opened from the board: where it is on the journey, the one thing to do now,
 * its note (editable when it is the viewer's turn), who added it and its history, and the action
 * that moves it on. Every move goes through the ingestion service's gate; nothing is faked here.
 */
export function ContributionDrawer({ sub, role, onClose }: { sub: Submission; role: Role; onClose: () => void }) {
  const { openForReview, editDraft, approve, resubmit, curatorApprove, reject, error, initiativeName } = useIngestion();
  const draft = useNoteDraft(sub.draft);
  const [busy, setBusy] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [confirmClose, setConfirmClose] = useState(false);
  const reasonBox = useRef<HTMLDivElement>(null);

  // The reason field opens below the note; bring it above the sticky footer.
  useEffect(() => {
    if (rejecting) reasonBox.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [rejecting]);

  // A contributor opening a fresh draft starts reviewing it; no separate "Review this draft" step.
  const opened = useRef(false);
  useEffect(() => {
    if (role === "contributor" && sub.state === "DRAFTED" && !opened.current) {
      opened.current = true;
      openForReview(sub.id);
    }
  }, [role, sub.state, sub.id, openForReview]);

  const editable =
    role === "contributor" ? sub.state === "UNDER_REVIEW" || sub.state === "REJECTED" : sub.state === "PENDING";

  async function saveIfNeeded(): Promise<boolean> {
    if (!draft.dirty || !draft.result) return true;
    const ok = await editDraft(sub.id, draft.result);
    if (ok) draft.saved();
    return ok;
  }

  async function run(action: () => Promise<unknown>, save = true) {
    setBusy(true);
    try {
      if (!save || (await saveIfNeeded())) await action();
    } finally {
      setBusy(false);
    }
  }

  // Closing with unsaved edits asks first (in the footer), so typed work is never lost silently.
  const requestClose = () => (editable && draft.dirty ? setConfirmClose(true) : onClose());

  const step = journeyStep(sub.state);
  const sentBack = sub.state === "REJECTED";

  return (
    <Drawer
      title={sub.filename}
      meta={[
        formatWord(sub.format),
        initiativeName(sub.initiative),
        role === "curator" ? `added by ${sub.provenance.contributor}` : null,
        when(sub.provenance.captured_at),
      ]
        .filter(Boolean)
        .join(" · ")}
      onClose={requestClose}
      footer={
        confirmClose ? (
          <>
            <span className={s.footNote}>You have changes that aren’t saved.</span>
            <button type="button" className={s.btn} onClick={() => setConfirmClose(false)}>
              Keep editing
            </button>
            <button type="button" className={`${s.btn} ${s.danger}`} onClick={onClose}>
              Discard
            </button>
            <button
              type="button"
              className={`${s.btn} ${s.primary}`}
              disabled={busy}
              onClick={() => run(async () => onClose())}
            >
              Save and close
            </button>
          </>
        ) : (
        <Footer
          role={role}
          sub={sub}
          editable={editable}
          dirty={draft.dirty}
          gaps={draft.gaps}
          busy={busy}
          rejecting={rejecting}
          reasonReady={reason.trim().length > 0}
          onSave={() => run(async () => undefined)}
          onSend={() => run(() => (sentBack ? resubmit(sub.id) : approve(sub.id)))}
          onSignOff={() => run(() => curatorApprove(sub.id))}
          onStartReject={() => setRejecting(true)}
          onCancelReject={() => {
            setRejecting(false);
            setReason("");
          }}
          onReject={() =>
            run(async () => {
              await reject(sub.id, reason.trim());
              setRejecting(false);
              setReason("");
            }, false)
          }
          onClose={onClose}
        />
        )
      }
    >
      <ol className={s.journey} aria-label="Where this contribution is">
        {JOURNEY.map((label, i) => {
          const done = i < step;
          const now = i === step;
          const cls = now ? (sentBack ? s.stepBack : s.stepNow) : done ? s.stepDone : "";
          return (
            <li key={label} className={`${s.step} ${cls}`} aria-current={now ? "step" : undefined}>
              {done && <Icon name="check" size="1em" />}
              {now && sentBack ? "Sent back to you" : label}
            </li>
          );
        })}
      </ol>

      <p className={s.todo}>{todo(sub, role)}</p>

      {error && (
        <div className={`${s.notice} ${s.noticeDanger}`} role="alert">
          <strong>That didn’t go through</strong>
          <p>{error}</p>
        </div>
      )}

      {sentBack && sub.rejectionReason && (
        <div className={`${s.notice} ${s.noticeDanger}`}>
          <strong>{role === "contributor" ? "What the curator asked for" : "Your reason"}</strong>
          <p>{sub.rejectionReason}</p>
        </div>
      )}

      {sub.state === "SUBMITTED" || !sub.draft || !draft.edited ? (
        <div className={s.drafting} role="status">
          <span className={s.spinner} aria-hidden />
          Drafting the note…
        </div>
      ) : (
        <NoteForm
          note={sub.draft}
          edited={draft.edited}
          editable={editable && !busy}
          provenance={sub.provenance}
          update={draft.update}
          summaryConfirmed={draft.summaryConfirmed}
          confirmSummary={draft.confirmSummary}
        />
      )}

      {rejecting && (
        <div className={s.reason} ref={reasonBox}>
          <label className={s.label} htmlFor="reject-reason">
            Why are you sending it back?
            <span className={s.labelHint}>{sub.provenance.contributor} sees this and can fix it.</span>
          </label>
          <textarea
            id="reject-reason"
            className={`${s.field} ${s.fieldSans}`}
            rows={3}
            autoFocus
            value={reason}
            placeholder="Say what needs to change, for example: describe which regions this covers."
            onChange={(e) => setReason(e.target.value)}
          />
        </div>
      )}

      <details className={s.more}>
        <summary>
          Who added it, and its history
          <span className={s.summaryHint}>{STATE_LABEL[sub.state]}</span>
        </summary>
        <div className={s.moreBody}>
          <dl className={s.facts}>
            <dt>Added by</dt>
            <dd>{sub.provenance.contributor}</dd>
            <dt>Made by</dt>
            <dd>{sub.provenance.author || "Not given"}</dd>
            <dt>Comes from</dt>
            <dd>{sub.provenance.source_url || "Not given"}</dd>
            <dt>Will be saved as</dt>
            <dd>{sub.targetPlacement}</dd>
          </dl>
          <ol className={s.history} aria-label="History">
            {sub.history.map((h, i) => (
              <li key={i}>
                <time dateTime={h.at}>{fullDate(h.at)}</time>
                <span>
                  {STATE_LABEL[h.state]} · {h.actor}
                  {h.note && <span className={s.historyNote}>{h.note}</span>}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </details>
    </Drawer>
  );
}

function Footer(p: {
  role: Role;
  sub: Submission;
  editable: boolean;
  dirty: boolean;
  gaps: number;
  busy: boolean;
  rejecting: boolean;
  reasonReady: boolean;
  onSave: () => void;
  onSend: () => void;
  onSignOff: () => void;
  onStartReject: () => void;
  onCancelReject: () => void;
  onReject: () => void;
  onClose: () => void;
}) {
  const gapsNote = p.gaps > 0 ? (
    <span className={`${s.footNote} ${s.footGap}`}>
      {p.gaps} {p.gaps === 1 ? "gap" : "gaps"} left
    </span>
  ) : (
    <span className={s.footNote}>{p.dirty ? "Unsaved changes" : "No gaps left"}</span>
  );

  if (p.role === "contributor" && p.editable) {
    return (
      <>
        {gapsNote}
        {p.dirty && (
          <button type="button" className={s.btn} onClick={p.onSave} disabled={p.busy}>
            Save draft
          </button>
        )}
        <button type="button" className={`${s.btn} ${s.primary}`} onClick={p.onSend} disabled={p.busy}>
          {p.busy ? "Sending…" : p.sub.state === "REJECTED" ? "Send it again" : "Send to the curators"}
        </button>
      </>
    );
  }

  if (p.role === "curator" && p.editable) {
    if (p.rejecting) {
      return (
        <>
          <span className={s.footNote}>The note goes back to {p.sub.provenance.contributor} with your reason.</span>
          <button type="button" className={s.btn} onClick={p.onCancelReject} disabled={p.busy}>
            Cancel
          </button>
          <button type="button" className={`${s.btn} ${s.danger}`} onClick={p.onReject} disabled={p.busy || !p.reasonReady}>
            Send back to {p.sub.provenance.contributor}
          </button>
        </>
      );
    }
    return (
      <>
        {p.dirty ? <span className={s.footNote}>Your edits are saved as a curator edit.</span> : gapsNote}
        {p.dirty && (
          <button type="button" className={s.btn} onClick={p.onSave} disabled={p.busy}>
            Save edits
          </button>
        )}
        <button type="button" className={`${s.btn} ${s.danger}`} onClick={p.onStartReject} disabled={p.busy}>
          Send back…
        </button>
        <button type="button" className={`${s.btn} ${s.primary}`} onClick={p.onSignOff} disabled={p.busy}>
          {p.busy ? "Signing off…" : "Sign off"}
        </button>
      </>
    );
  }

  return (
    <>
      <span className={s.footNote}>{p.sub.state === "LIVE" ? "Nothing left to do." : "Nothing for you to do right now."}</span>
      <button type="button" className={s.btn} onClick={p.onClose}>
        Close
      </button>
    </>
  );
}

function fullDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
