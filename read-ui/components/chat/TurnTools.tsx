"use client";

import { useState } from "react";
import { Icon } from "@/components/Icon";
import { costDetail, downloadName, exportTurn, formatCost, rateTurn, unrateTurn, type Feedback, type Format, type Turn } from "@/lib/conversations";
import s from "@/components/ingestion/ingest.module.scss";
import c from "./chat.module.scss";

const SAID: Record<Feedback["rating"], string> = { up: "helpful", down: "not helpful" };

/**
 * What a reader does with one answer or reply: copy it with its numbered sources, download it, and
 * rate it. A rating is the one thing that lets an admin read a turn, so the reader is told before
 * sending it, and can withdraw it.
 */
export function TurnTools({ id, n, turn, heading, onTurn }: {
  id: string;
  n: number;
  turn: Turn;
  heading: string;
  onTurn: (t: Turn) => void;
}) {
  const [rating, setRating] = useState<Feedback["rating"] | null>(null); // chosen, not yet sent
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");
  const [error, setError] = useState<string | null>(null);
  const sent = turn.feedback;

  async function run(work: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    setSaid("");
    try {
      await work();
      setSaid(done);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  // The text is fetched inside the click, so the browser keeps it a copy the person asked for (Safari).
  const copy = () =>
    run(() => navigator.clipboard.write([new ClipboardItem({
      "text/plain": exportTurn(id, n, "text").then((b) => new Blob([b], { type: "text/plain" })),
    })]), "Copied with its sources.");

  const download = (format: Exclude<Format, "text">) =>
    run(async () => {
      const url = URL.createObjectURL(await exportTurn(id, n, format));
      const a = document.createElement("a");
      a.href = url;
      a.download = downloadName(heading, format);
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, "Downloaded.");

  const send = () =>
    run(async () => {
      onTurn(await rateTurn(id, n, rating!, reason));
      setRating(null);
      setReason("");
    }, "Thank you: your feedback was sent.");

  const withdraw = () => run(async () => onTurn(await unrateTurn(id, n)), "Feedback withdrawn.");

  return (
    <div className={c.turnTools}>
      <div className={c.toolRow}>
        <button type="button" className={s.textBtn} onClick={copy} disabled={busy}>Copy</button>
        <button type="button" className={s.textBtn} onClick={() => download("markdown")} disabled={busy}>Markdown</button>
        <button type="button" className={s.textBtn} onClick={() => download("docx")} disabled={busy}>Word</button>
        {turn.cost && (
          <span className={c.turnCost} title={`This turn: ${costDetail(turn.cost)}`}>
            {formatCost(turn.cost.usd)}
          </span>
        )}
        <span className={c.rate} role="group" aria-label="Rate this answer">
          {(["up", "down"] as const).map((r) => (
            <button key={r} type="button" className={c.rateBtn} aria-label={`Rate it ${SAID[r]}`} disabled={busy}
              aria-pressed={(rating ?? sent?.rating) === r} onClick={() => (setRating(rating === r ? null : r), setSaid(""))}>
              <Icon name={r} size={16} />
            </button>
          ))}
        </span>
      </div>

      {rating ? (
        <form className={c.rateForm} onSubmit={(e) => (e.preventDefault(), send())}>
          <label htmlFor={`why-${id}-${n}`}>
            {rating === "up" ? "What made it helpful? (optional)" : "What was wrong or missing? (optional)"}
          </label>
          <textarea id={`why-${id}-${n}`} className={`${s.field} ${s.fieldSans}`} value={reason} maxLength={2000} rows={2}
            onChange={(e) => setReason(e.target.value)} autoFocus />
          <p className={c.rateNotice}>
            <Icon name="lock" size={13} />
            An admin will see this message, WDB’s answer and your reason, to improve WDB. Nothing else from this
            conversation, and not who you are.
          </p>
          <span className={c.rateActions}>
            <button type="submit" className={c.rateSend} disabled={busy}>Send feedback</button>
            <button type="button" className={s.textBtn} onClick={() => setRating(null)}>Cancel</button>
          </span>
        </form>
      ) : sent && (
        <p className={c.rateSent}>
          You rated it {SAID[sent.rating]}{sent.reason && <> · “{sent.reason}”</>} · An admin can see this answer.{" "}
          <button type="button" className={s.textBtn} onClick={withdraw} disabled={busy}>Withdraw</button>
        </p>
      )}

      <p className={error ? c.rateError : c.rateSaid} role={error ? "alert" : "status"}>{error ?? said}</p>
    </div>
  );
}
