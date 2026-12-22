"use client";

import Link from "next/link";
import type { Draft, Message } from "@/lib/conversations";
import { openWelcome } from "@/lib/quickstartStore";
import { askInClaude, openClaude } from "@/components/ClaudeDialog";
import cl from "@/components/claude.module.scss";
import a from "@/components/answer/answer.module.scss";
import { Composer } from "./Composer";
import c from "./chat.module.scss";
import styles from "./intro.module.scss";

/** Real questions, one per kind of answer, so a first-time visitor sees what WDB can do. */
const EXAMPLES: { question: string; kind: string }[] = [
  {
    question: "Which datasets feed Peskas, how does Peskas validate catch survey data, and what is the average total catch per trip in Kwale?",
    kind: "Documents, data and recorded links together",
  },
  { question: "Average total catch per trip by county in Kenya?", kind: "A figure computed from a dataset" },
  { question: "What projects operate in Kenya?", kind: "Connections recorded in the knowledge graph" },
  {
    question: "Which projects operate in Kenya, and what is the total catch landed in Mombasa?",
    kind: "Partly answerable: shows what is missing",
  },
  {
    question: "What is the impact of salmon cage farming on fjord water quality in Norway?",
    kind: "Outside the knowledge base: shows an honest refusal",
  },
];

/** A new conversation: what WDB is, the composer, and questions to start from. */
export function Intro({
  onSend,
  about,
  aboutError,
  restore,
}: {
  onSend: (m: Message) => void;
  about: Draft | null;
  aboutError: string | null;
  restore?: Message | null;
}) {
  return (
    <div className={styles.intro}>
      <div className={a.row}>
        <div className={a.main}>
          <h1 className={styles.introTitle}>Ask WorldFish’s knowledge base</h1>
          <p className={styles.standfirst}>Answered only from WorldFish’s own sources, every part cited.</p>
          {aboutError && (
            <div className={c.failed} role="alert">
              <h3>The idea could not be brought in</h3>
              <p>{aboutError}</p>
            </div>
          )}
          <Composer onSend={onSend} busy={false} large canAttach initialDraft={about} restore={restore} />
          <div className={cl.alt}>
            <span>Prefer Claude? Ask WDB there, with the same sources.</span>
            <button type="button" className={cl.ask} onClick={askInClaude}>
              Ask in Claude
            </button>
            <button type="button" className={cl.how} onClick={openClaude}>
              How it works
            </button>
          </div>

          <h2 className={styles.examplesTitle}>Try a question</h2>
          <ul className={styles.examples}>
            {EXAMPLES.map((ex) => (
              <li key={ex.question}>
                <button type="button" className={styles.example} onClick={() => onSend({ message: ex.question, draft: null })}>
                  <span className={styles.exampleQ}>{ex.question}</span>
                  <span className={styles.exampleKind}>{ex.kind}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>

        <aside className={`${a.side} ${styles.introSide}`}>
          <h2 className={styles.sideTitle}>What an answer contains</h2>
          <dl className={styles.kinds}>
            <div>
              <dt>
                <span className={`${a.sq} ${a.sqDoc}`} aria-hidden />
                From documents
              </dt>
              <dd>A written answer whose numbered references open the exact passage they quote.</dd>
            </div>
            <div>
              <dt>
                <span className={`${a.sq} ${a.sqData}`} aria-hidden />
                Computed from data
              </dt>
              <dd>Figures calculated from WorldFish datasets, with the query and rows behind them.</dd>
            </div>
            <div>
              <dt>
                <span className={`${a.sq} ${a.sqGraph}`} aria-hidden />
                Recorded links
              </dt>
              <dd>How projects, datasets, places and people connect across initiatives.</dd>
            </div>
            <div>
              <dt>
                <span className={`${a.sq} ${a.sqMissing}`} aria-hidden />
                Not in the knowledge base
              </dt>
              <dd>Parts the knowledge base cannot answer are listed, never filled in.</dd>
            </div>
            <div>
              <dt>
                <span className={`${a.sq} ${styles.sqNone}`} aria-hidden />
                WDB’s advice
              </dt>
              <dd>
                When you ask a feasibility or strategy question, or bring a draft, WDB may add clearly labelled advice
                grounded in what the knowledge base holds.
              </dd>
            </div>
          </dl>
          <p className={styles.sideMore}>
            New here?{" "}
            <button type="button" className={styles.sideLink} onClick={openWelcome}>
              Open quickstart
            </button>
            . Something missing? <Link href="/add">Add it to the knowledge base</Link>.
          </p>
        </aside>
      </div>
    </div>
  );
}
