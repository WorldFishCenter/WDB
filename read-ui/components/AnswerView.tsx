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
import s from "./answer/answer.module.scss";

/**
 * One answer, set as an annotated paper: the question as title, a line saying what it was drawn
 * from, anything not found, then the computed figures, the written answer with its passages in
 * the margin, and the graph links. The outline rail sits to the left on wide screens.
 */
export function AnswerView({ answer }: { answer: RouterAnswer }) {
  // A new answer is a fresh exploration (graph selection, hover links).
  return (
    <ExplorationProvider key={answer.question}>
      <Paper answer={answer} />
    </ExplorationProvider>
  );
}

function Paper({ answer }: { answer: RouterAnswer }) {
  const [graphView, setGraphView] = useState<"list" | "graph">("list");
  const by = (m: Mode) => answer.claims.filter((c) => c.mode === m);
  const [a, b, c] = [by("A"), by("B"), by("C")];
  const cov = coverage(answer);
  const refusal = answer.claims.length === 0 && answer.figures.length === 0 && answer.verdict !== "GROUNDED";

  return (
    <div className={s.page}>
      <article className={s.sheet}>
        <header className={s.row}>
          <div className={s.main}>
            <h1 className={s.title}>{answer.question}</h1>
            {!refusal && <CoverageLine cov={cov} />}
          </div>
        </header>

        {refusal ? (
          <Refusal answer={answer} />
        ) : (
          <>
            {cov.missing > 0 && <NotFound answer={answer} />}

            {(c.length > 0 || answer.figures.length > 0) && (
              <Section id="computed" sq={s.sqData} title="Computed from data" count={cov.computed}>
                <ComputedSection claims={c} figures={answer.figures} />
              </Section>
            )}

            {b.length > 0 && (
              <Section id="written" sq={s.sqDoc} title="Written answer" count={cov.passages} countLabel="passages">
                <WrittenAnswer claims={b} />
              </Section>
            )}

            {a.length > 0 && (
              <Section
                id="connections"
                sq={s.sqGraph}
                title="How it connects"
                count={a.length}
                countLabel="links"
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

        <footer className={s.row}>
          <p className={`${s.main} ${s.fine}`}>
            Answered from what the knowledge base records, not from the wider world.
          </p>
        </footer>
      </article>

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
  count,
  countLabel,
  tools,
  children,
}: {
  id: string;
  sq: string;
  title: string;
  count: number;
  countLabel?: string;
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
            {countLabel && (
              <span className={s.h2Count}>
                {count.toLocaleString("en")} {countLabel}
              </span>
            )}
          </h2>
          {tools && <div className={s.headTools}>{tools}</div>}
        </div>
      </div>
      {children}
    </section>
  );
}
