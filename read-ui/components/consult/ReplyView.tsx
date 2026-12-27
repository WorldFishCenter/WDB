"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { isCitationA, isCitationB, type Reply } from "@/lib/contract";
import type { Turn } from "@/lib/conversations";
import { cleanQuote } from "@/lib/answerFormat";
import { markerRuns, numberCitations, paragraphs } from "@/lib/consultFormat";
import { Chart } from "../answer/ComputedSection";
import { GapList } from "../answer/Gaps";
import { Proposals } from "../answer/Proposals";
import { SourceLink } from "../SourceLink";
import a from "../answer/answer.module.scss";
import c from "./consult.module.scss";

const IDEAS_PAGE = 10;

/**
 * One consultation reply (architecture §7.1): what WDB did with the draft, said once above an
 * opening; what the knowledge base holds, in the reading voice with a numbered source beside it;
 * WDB's own advice in the muted working voice; what proposals say on the questions asked, quoted apart;
 * related ideas and proposals, the reader's own marked,
 * as ideas and never as sources, a page at a time; what the knowledge base does not hold, stated;
 * and the questions WDB asked it.
 */
export function ReplyView({ turn, scope }: { turn: Turn & { reply: Reply }; scope: string }) {
  const { parts, unanswered_detail: gaps, notice, ideas = [], proposals = [] } = turn.reply;
  const { refs, nums } = useMemo(() => numberCitations(parts), [parts]);
  const paras = useMemo(() => paragraphs(parts, nums), [parts, nums]);
  const figures = turn.asked.flatMap((q) => q.figures);
  const [shownIdeas, setShownIdeas] = useState(IDEAS_PAGE);
  return (
    <div className={a.row}>
      <div className={a.main}>
        {notice && <p className={c.notice}>{notice}</p>}
        {paras.length > 0 ? (
          <div className={a.prose}>
            {paras.map((para, i) => (
              <p key={i}>
                {para.map((seg, j) =>
                  seg.advice ? (
                    <span key={j} className={c.advice}>
                      {(j === 0 || !para[j - 1].advice) && <span className={c.adviceLabel}>WDB’s advice: </span>}
                      {seg.text}
                    </span>
                  ) : (
                    <span key={j}>
                      {seg.text}
                      {markerRuns(seg.nums).map(([from, to]) => (
                        <a
                          key={from}
                          href={`#${scope}-ref-${from}`}
                          className={a.cite}
                          aria-label={from === to ? `Source ${from}` : `Sources ${from} to ${to}`}
                        >
                          {from === to ? from : `${from}–${to}`}
                        </a>
                      ))}
                    </span>
                  ),
                )}
              </p>
            ))}
          </div>
        ) : (
          <p className={a.fine}>WDB wrote no reply this time; what the knowledge base does not hold is below.</p>
        )}

        {figures.map((f, i) => (
          <Chart key={i} figure={f} index={i + 1} />
        ))}

        {proposals.length > 0 && (
          <Proposals
            proposals={proposals}
            id={`${scope}-proposals`}
            level="h3"
            refused={!parts.some((p) => p.type === "claim")}
          />
        )}

        {ideas.length > 0 && (
          <section className={c.ideas} aria-labelledby={`${scope}-ideas`}>
            <h3 id={`${scope}-ideas`} className={c.ideasTitle}>Ideas and proposals on the same things</h3>
            <p className={c.ideasNote}>
              Ideas, not sources: nothing above rests on them.
              {ideas.length > IDEAS_PAGE && ` Showing ${Math.min(shownIdeas, ideas.length)} of ${ideas.length}, closest first.`}
            </p>
            <ul>
              {ideas.slice(0, shownIdeas).map((idea) => (
                <li key={idea.item}>
                  <Link href={`/items/${idea.item}`}>{idea.title}</Link>
                  <span>
                    {idea.by}
                    {idea.own && " (added by you)"}, also about {idea.shares.join(", ")}
                  </span>
                </li>
              ))}
            </ul>
            {ideas.length > shownIdeas && (
              <button type="button" className={a.linkBtn} onClick={() => setShownIdeas((n) => n + IDEAS_PAGE)}>
                Show more
              </button>
            )}
          </section>
        )}

        {gaps.length > 0 && (
          <div className={a.missing}>
            <h3 className={a.missingTitle}>Not in the knowledge base</h3>
            <GapList gaps={gaps} question="" />
          </div>
        )}

        {turn.asked.length > 0 && (
          <details className={a.reveal}>
            <summary>What WDB asked the knowledge base ({turn.asked.length})</summary>
            <ul className={`${a.revealBody} ${c.asked}`}>
              {turn.asked.map((q, i) => (
                <li key={i}>
                  {q.question}
                  <span>
                    {q.claims.length > 0
                      ? `${q.claims.length} ${q.claims.length === 1 ? "statement" : "statements"} found`
                      : q.unanswered_detail[0]?.detail ?? "nothing found"}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>

      {refs.length > 0 && (
        <aside className={a.side} aria-label="Sources">
          <ol className={c.refs}>
            {refs.map((r, i) => (
              <li key={i} id={`${scope}-ref-${i + 1}`}>
                <span className={c.refNum}>{i + 1}</span>
                <span>
                  <SourceLink cite={r}>{r.title || r.source_file}</SourceLink>
                  {isCitationB(r) ? (
                    <>
                      {r.location && `, ${r.location}`}
                      <span className={c.refQuote}>“{cleanQuote(r.quote)}”</span>
                    </>
                  ) : isCitationA(r) ? (
                    <span className={c.refQuote}>{`${r.subject} ${r.relation} ${r.object}`}</span>
                  ) : (
                    <span className={c.refQuote}>computed from the data</span>
                  )}
                </span>
              </li>
            ))}
          </ol>
        </aside>
      )}
    </div>
  );
}
