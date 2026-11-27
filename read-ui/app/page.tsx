"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Header, type Health } from "@/components/Header";
import { QueryForm } from "@/components/QueryForm";
import { AnswerView } from "@/components/AnswerView";
import { SourceViewerProvider } from "@/components/source/SourceViewerProvider";
import { GlobalGraphExplorer } from "@/components/GlobalGraphExplorer";
import { GraphDataProvider } from "@/lib/graphStore";
import { askQuestion, ApiError } from "@/lib/api";
import type { RouterAnswer } from "@/lib/contract";
import a from "@/components/answer/answer.module.scss";
import styles from "./page.module.scss";

/** Real questions, one per kind of answer, so a first-time visitor sees what WDB can do. */
const EXAMPLES: { question: string; kind: string }[] = [
  {
    question: "Which datasets feed Peskas, how does Peskas validate catch survey data, and what is the average total catch per trip in Kwale?",
    kind: "Documents, data and graph links together",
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

export default function Home() {
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(false);
  const [question, setQuestion] = useState<string | null>(null);
  const [answer, setAnswer] = useState<RouterAnswer | null>(null);
  const [error, setError] = useState<{ message: string; unreachable: boolean } | null>(null);
  const [explore, setExplore] = useState(false);

  const handleAsk = useCallback(async (q: string) => {
    setQuestion(q);
    setLoading(true);
    setError(null);
    setAnswer(null);
    window.scrollTo({ top: 0 });
    try {
      setAnswer(await askQuestion(q));
    } catch (e) {
      const err = e as ApiError;
      setError({ message: err.message, unreachable: err.kind === "unreachable" });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then(setHealth)
      .catch(() => setHealth({ ok: false, target: "unknown" }));
  }, []);

  // Deep links: /?q=… asks a question (shareable answers); /?explore=1 opens the graph explorer.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const q = params.get("q");
    if (q && q.trim()) handleAsk(q.trim());
    if (params.has("explore")) setExplore(true);
  }, [handleAsk]);

  const asked = question !== null;

  return (
    <GraphDataProvider>
      <SourceViewerProvider>
        <Header
          health={health}
          onExploreGraph={() => setExplore(true)}
          center={asked ? <QueryForm key={question} onSubmit={handleAsk} loading={loading} initial={question} /> : undefined}
        />

        <main>
          {!asked && <Intro onAsk={handleAsk} loading={loading} />}
          {asked && loading && <Loading question={question} />}
          {asked && error && <ErrorState question={question} error={error} />}
          {asked && answer && !loading && <AnswerView answer={answer} />}
        </main>

        {explore && <GlobalGraphExplorer onClose={() => setExplore(false)} />}
      </SourceViewerProvider>
    </GraphDataProvider>
  );
}

function Intro({ onAsk, loading }: { onAsk: (q: string) => void; loading: boolean }) {
  return (
    <div className={styles.intro}>
      <div className={a.row}>
        <div className={a.main}>
          <h1 className={styles.introTitle}>Ask WorldFish’s knowledge base</h1>
          <p className={styles.standfirst}>
            The Digital Brain links datasets, documents and notes from across WorldFish’s
            initiatives. Ask a question in plain words: the answer is drawn only from those sources,
            every part shows where it came from, and anything the knowledge base does not cover is
            said plainly.
          </p>
          <QueryForm onSubmit={onAsk} loading={loading} large />

          <h2 className={styles.examplesTitle}>Try a question</h2>
          <ul className={styles.examples}>
            {EXAMPLES.map((ex) => (
              <li key={ex.question}>
                <button type="button" className={styles.example} onClick={() => onAsk(ex.question)} disabled={loading}>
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
                Graph links
              </dt>
              <dd>How projects, datasets, places and people connect across initiatives.</dd>
            </div>
            <div>
              <dt>
                <span className={`${a.sq} ${a.sqMissing}`} aria-hidden />
                Not found
              </dt>
              <dd>Parts the knowledge base cannot answer are listed, never filled in.</dd>
            </div>
          </dl>
          <p className={styles.sideMore}>
            Something missing? <Link href="/contribute">Add it to the knowledge base</Link>.
          </p>
        </aside>
      </div>
    </div>
  );
}

function Loading({ question }: { question: string }) {
  return (
    <div className={a.page}>
      <div className={a.sheet}>
        <div className={a.row}>
          <div className={a.main} aria-live="polite" aria-busy="true">
            <h1 className={a.title}>{question}</h1>
            <p className={a.coverage}>Searching documents, datasets and the knowledge graph…</p>
            <div className={styles.progress} aria-hidden />
            <div className={styles.skeleton} aria-hidden>
              {[92, 100, 84, 96, 60, 0, 88, 100, 72].map((w, i) => (
                <span key={i} style={{ width: `${w}%` }} />
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function ErrorState({ question, error }: { question: string; error: { message: string; unreachable: boolean } }) {
  return (
    <div className={a.page}>
      <div className={a.sheet}>
        <div className={a.row}>
          <div className={a.main}>
            <h1 className={a.title}>{question}</h1>
            <div className={styles.error} role="alert">
              <h2 className={styles.errorTitle}>
                {error.unreachable ? "WDB’s answer service isn’t running" : "Something went wrong while answering"}
              </h2>
              <p>{error.message}</p>
              {error.unreachable && (
                <p className={styles.errorHint}>
                  Start it from the repository root with <code>uv run uvicorn wdb_api.app:app</code>, then ask again.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
