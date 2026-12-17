"use client";

import { useState } from "react";
import { isCitationA } from "@/lib/contract";
import { ExplorationProvider } from "@/lib/exploration";
import { checkIdea, type IdeaSection } from "@/lib/items";
import { WrittenAnswer } from "@/components/answer/WrittenAnswer";
import { SourceLink } from "@/components/SourceLink";
import s from "@/components/ingestion/ingest.module.scss";
import x from "./items.module.scss";

const TITLES: Record<IdeaSection["key"], string> = {
  before: "Work done before, and what happened",
  datasets: "Datasets that cover its places and species",
  people: "People and partners who worked on it",
  gaps: "What the knowledge base does not have",
};

/** Check an idea: what the knowledge base offers to make it real, each point citing its items. */
export function IdeaCheck({ id }: { id: string }) {
  const [sections, setSections] = useState<IdeaSection[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setSections((await checkIdea(id)).sections);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <section className={x.section} aria-labelledby="check">
      <h2 id="check">Check this idea</h2>
      <p>
        See what the knowledge base already holds on it, from what you can see. The check is not saved,
        and your idea stays as private as it is.
      </p>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy} onClick={run}>
          {busy ? "Checking…" : sections ? "Check again" : "Check this idea"}
        </button>
      </div>
      {error && (
        <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
          <strong>The check didn’t run</strong>
          <p>{error}</p>
        </div>
      )}
      {sections?.map(({ key, answer }) => (
        <div key={key} className={x.section}>
          <h3>{TITLES[key]}</h3>
          {key === "before" && answer.claims.length > 0 && (
            <ExplorationProvider>
              <WrittenAnswer claims={answer.claims} />
            </ExplorationProvider>
          )}
          {key !== "before" && answer.claims.length > 0 && (
            <ul className={x.rows}>
              {answer.claims.map((claim, i) => (
                <li key={i}>
                  <span className={x.grow}>
                    {claim.text}
                    {claim.citations.filter(isCitationA).map((c, j) => (
                      <span key={j} className={x.quote}>
                        <SourceLink cite={c}>{c.title || c.source_file}</SourceLink>
                        {c.note && <>: “{c.note}”</>}
                      </span>
                    ))}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {answer.unanswered_detail.length > 0 && (
            <ul className={x.rows}>
              {answer.unanswered_detail.map((u, i) => (
                <li key={i}>
                  <span className={x.grow}>
                    {key === "gaps" && u.code === "NO_COVERAGE" ? <><b>{u.part}</b>: {u.detail}</> : `Nothing found: ${u.detail}.`}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {key === "gaps" && answer.unanswered_detail.length === 0 && (
            <p className={s.columnEmpty}>Everything the idea names also appears in other items.</p>
          )}
        </div>
      ))}
    </section>
  );
}
