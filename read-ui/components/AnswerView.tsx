"use client";

import { useState } from "react";
import type { Mode, RouterAnswer } from "@/lib/contract";
import { coverage } from "@/lib/answerFormat";
import { ExplorationProvider } from "@/lib/exploration";
import { ComputedSection } from "./answer/ComputedSection";
import { WrittenAnswer } from "./answer/WrittenAnswer";
import { Connections } from "./answer/Connections";
import { NotFound, Refusal } from "./answer/Gaps";
import { CoverageLine, Outline } from "./answer/Outline";
import { Proposals } from "./answer/Proposals";
import s from "./answer/answer.module.scss";

/**
 * One answer, set as an annotated paper: the question as title, a line saying what it was drawn
 * from, anything not in the knowledge base, then the computed figures, the written answer with
 * its passages in the margin, and the recorded links; then, apart, what proposals say, beside a
 * refusal too. The outline rail sits to the left on wide screens.
 * `inThread`: an entry of a conversation, whose heading is the person's own words, so it has no
 * title and no rail; `scope` keeps its ids apart from the other entries'.
 */
export function AnswerView({ answer, scope = "", inThread = false }: { answer: RouterAnswer; scope?: string; inThread?: boolean }) {
  // A new answer is a fresh exploration (graph selection, hover links).
  return (
    <ExplorationProvider key={answer.question}>
      <Paper answer={answer} scope={scope} inThread={inThread} />
    </ExplorationProvider>
  );
}

function Paper({ answer, scope, inThread }: { answer: RouterAnswer; scope: string; inThread: boolean }) {
  const [graphView, setGraphView] = useState<"list" | "graph">("list");
  const by = (m: Mode) => answer.claims.filter((c) => c.mode === m);
  const [a, b, c] = [by("A"), by("B"), by("C")];
  const cov = coverage(answer);
  const refusal = answer.claims.length === 0 && answer.figures.length === 0 && answer.verdict !== "GROUNDED";

  const sheet = (
    <article className={inThread ? undefined : s.sheet}>
      <header className={`${s.row} ${s.answerHead}`}>
        <div className={s.main}>
          {!inThread && <h1 className={s.title}>{answer.question}</h1>}
          {!refusal && <CoverageLine cov={cov} />}
        </div>
      </header>

      {refusal ? (
        <Refusal answer={answer} scope={scope} />
      ) : (
        <>
          {cov.missing > 0 && <NotFound answer={answer} scope={scope} />}

          {(c.length > 0 || answer.figures.length > 0) && (
            <Section id={`${scope}computed`} sq={s.sqData} title="Computed from the data">
              <ComputedSection claims={c} figures={answer.figures} />
            </Section>
          )}

          {b.length > 0 && (
            <Section id={`${scope}written`} sq={s.sqDoc} title="From the documents">
              <WrittenAnswer claims={b} scope={scope} />
            </Section>
          )}

          {a.length > 0 && (
            <Section
              id={`${scope}connections`}
              sq={s.sqGraph}
              title="How it connects"
              tools={
                answer.associations.length > 0 && (
                  <div className={s.segmented} role="group" aria-label="Show connections as">
                    {(["list", "graph"] as const).map((v) => (
                      <button
                        key={v}
                        type="button"
                        className={`${s.segBtn} ${graphView === v ? s.segOn : ""}`}
                        aria-pressed={graphView === v}
                        onClick={() => setGraphView(v)}
                      >
                        {v === "list" ? "List" : "Graph"}
                      </button>
                    ))}
                  </div>
                )
              }
            >
              <Connections
                claims={a}
                associations={answer.associations}
                view={graphView}
                onView={setGraphView}
              />
            </Section>
          )}
        </>
      )}

      {answer.proposals?.length ? (
        <div className={s.row}>
          <div className={s.main}>
            <Proposals
              proposals={answer.proposals}
              id={`${scope}proposals`}
              level="h2"
              refused={answer.verdict === "UNGROUNDED"}
            />
          </div>
        </div>
      ) : null}

      {!inThread && (
        <footer className={s.row}>
          <p className={`${s.main} ${s.fine}`}>
            Answered from what the knowledge base records, not from the wider world.
          </p>
        </footer>
      )}
    </article>
  );
  if (inThread) return sheet;

  return (
    <div className={s.page}>
      {sheet}
      <aside className={s.outline}>
        <Outline answer={answer} cov={cov} refusal={refusal} />
      </aside>
    </div>
  );
}

function Section({
  id,
  sq,
  title,
  tools,
  children,
}: {
  id: string;
  sq: string;
  title: string;
  tools?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className={s.section} aria-labelledby={`${id}-title`}>
      <div className={s.row}>
        <div className={`${s.main} ${s.sectionHead}`}>
          <h2 id={`${id}-title`} className={s.h2}>
            <span className={`${s.sq} ${sq}`} aria-hidden />
            {title}
          </h2>
          {tools && <div className={s.headTools}>{tools}</div>}
        </div>
      </div>
      {children}
    </section>
  );
}
