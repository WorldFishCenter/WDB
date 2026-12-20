"use client";

import { useEffect, useState } from "react";
import { AnswerView } from "@/components/AnswerView";
import { Icon } from "@/components/Icon";
import { ReplyView } from "@/components/consult/ReplyView";
import { Empty, Loading, Page, Problem } from "@/components/page/Page";
import { flagTurn, ratedTurns, type Rated } from "@/lib/admin";
import { isReply, type Turn } from "@/lib/conversations";
import { when } from "@/lib/items";
import x from "@/components/items/items.module.scss";
import f from "@/components/chat/feedback.module.scss";

type Tab = "down" | "up" | "scorecard";
const TABS: [Tab, string][] = [["down", "Not helpful"], ["up", "Helpful"], ["scorecard", "For the scorecard"]];
const shownIn = (r: Rated, tab: Tab) => (tab === "scorecard" ? r.feedback.scorecard : r.feedback.rating === tab);

/**
 * Admin: what readers said about WDB's answers (T47). Each entry is the one turn a reader rated,
 * never the conversation around it or who wrote it. An admin flags the ones to add to the scorecard;
 * the questions themselves are written into the knowledge base's scorecard by hand.
 */
export default function FeedbackPage() {
  const [rated, setRated] = useState<Rated[] | null>(null);
  const [tab, setTab] = useState<Tab>("down");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    ratedTurns().then(setRated, (e: Error) => setError(e.message));
  }, []);

  async function flag(r: Rated, scorecard: boolean) {
    setError(null);
    try {
      await flagTurn(r, scorecard);
      setRated((all) => all?.map((o) => (o === r ? { ...o, feedback: { ...o.feedback, scorecard } } : o)) ?? all);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  const shown = rated?.filter((r) => shownIn(r, tab)) ?? [];

  return (
    <Page
      width="wide"
      title="Feedback"
      lead="What readers said about WDB’s answers, newest first. You see only the answer they rated, with their message and reason: not the rest of their conversation, and not who they are."
    >
      {error && <Problem title={rated ? "That didn’t go through" : "Feedback cannot be loaded"}>{error}</Problem>}

      {!rated ? (
        !error && <Loading />
      ) : (
        <>
          <div className={x.choice} role="group" aria-label="Which feedback">
            {TABS.map(([t, label]) => (
              <button key={t} type="button" aria-pressed={tab === t} onClick={() => setTab(t)}>
                {label} <span className={x.count}>{rated.filter((r) => shownIn(r, t)).length}</span>
              </button>
            ))}
          </div>

          {shown.length === 0 ? (
            <Empty title={tab === "scorecard" ? "Nothing flagged yet" : "No feedback here yet"}>
              {tab === "scorecard"
                ? "Flag an answer with Add to the scorecard; then write its question into the scorecard in the knowledge base."
                : "When a reader rates an answer, it appears here."}
            </Empty>
          ) : (
            <ol className={f.list}>
              {shown.map((r) => (
                <Entry key={`${r.conversation}-${r.turn}`} r={r} onFlag={(on) => flag(r, on)} />
              ))}
            </ol>
          )}
        </>
      )}
    </Page>
  );
}

function Entry({ r, onFlag }: { r: Rated; onFlag: (on: boolean) => void }) {
  const turn: Turn = { ...r, brought: null };
  const scope = `f-${r.conversation}-${r.turn}`;
  return (
    <li className={f.entry}>
      <p className={f.meta}>
        <Icon name={r.feedback.rating} size={16} />
        <b>{r.feedback.rating === "up" ? "Helpful" : "Not helpful"}</b> · {when(r.feedback.at)}
        <label className={f.flag}>
          <input type="checkbox" checked={r.feedback.scorecard} onChange={(e) => onFlag(e.target.checked)} />
          Add to the scorecard
        </label>
      </p>
      <p className={f.reason}>{r.feedback.reason ? `“${r.feedback.reason}”` : "No reason given."}</p>
      <h2 className={f.message}>{r.message}</h2>
      <details className={f.answer}>
        <summary>WDB’s answer</summary>
        {isReply(turn) ? (
          <ReplyView turn={turn} scope={scope} />
        ) : (
          turn.asked[0] && <AnswerView answer={turn.asked[0]} scope={`${scope}-`} inThread />
        )}
      </details>
    </li>
  );
}
