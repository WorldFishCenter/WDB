"use client";

import type { RouterAnswer } from "@/lib/contract";
import { AnswerPane } from "./AnswerPane";
import { AssociationsPane } from "./AssociationsPane";
import { EntityView } from "./EntityView";
import { Refusal } from "./Refusal";
import { ExplorationProvider, useExploration } from "@/lib/exploration";
import { useGraphData } from "@/lib/graphStore";
import styles from "./answerview.module.scss";

/**
 * The balanced dual-view: the question echoes full-width, then the answer (left) and the
 * knowledge-graph stage (right) sit as co-equal, co-primary panes driven through shared state
 * (`ExplorationProvider` + session-level `GraphDataProvider`).
 */
export function AnswerView({ answer }: { answer: RouterAnswer }) {
  const nothingRendered = answer.claims.length === 0 && answer.figures.length === 0;

  if (nothingRendered && answer.verdict !== "GROUNDED") {
    return (
      <div className={styles.wrap}>
        <QuestionEcho question={answer.question} />
        <Refusal answer={answer} />
      </div>
    );
  }

  return (
    <div className={styles.wrap}>
      <QuestionEcho question={answer.question} />
      {/* key by question: a new answer is a fresh exploration; GraphDataProvider lives above so
          graph.json is never re-fetched on new questions. */}
      <ExplorationProvider key={answer.question}>
        <Workspace answer={answer} />
      </ExplorationProvider>
    </div>
  );
}

function Workspace({ answer }: { answer: RouterAnswer }) {
  const { focusEntity } = useExploration();
  const { graphError } = useGraphData();

  return (
    <>
      {graphError && (
        <div role="status" className={styles.graphNotice}>
          <strong>Knowledge graph unavailable.</strong> {graphError} The answer and its citations
          are unaffected.
        </div>
      )}
      <div className={styles.workspace}>
        <div className={styles.answerCol}>
          {focusEntity ? <EntityView entityId={focusEntity} /> : <AnswerPane answer={answer} />}
        </div>
        <div className={styles.graphCol}>
          <AssociationsPane associations={answer.associations} />
        </div>
      </div>
    </>
  );
}

function QuestionEcho({ question }: { question: string }) {
  return (
    <div className={styles.echo}>
      <span className={styles.echoLabel}>Question</span>
      <span className={styles.echoText}>{question}</span>
    </div>
  );
}
