"use client";

import Link from "next/link";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import styles from "./source.module.scss";

interface SourceState {
  path: string;
  loading: boolean;
  text?: string;
  error?: string;
  viewable: boolean;
}

interface SourceViewerCtx {
  /** Open the read-only viewer for a repo-relative source path. */
  openSource: (path: string) => void;
}

const Ctx = createContext<SourceViewerCtx | null>(null);

export function useSourceViewer(): SourceViewerCtx {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useSourceViewer must be used within <SourceViewerProvider>");
  return ctx;
}

/** A citation's source: its item page when it names an item (answering on the new store), else the
 *  old read-only viewer for a knowledge-base path (until the old modes go at T21). */
export function SourceLink({
  cite,
  className,
  children,
}: {
  cite: { item?: string; source_file: string };
  className?: string;
  children: React.ReactNode;
}) {
  const { openSource } = useSourceViewer();
  if (cite.item)
    return (
      <Link href={`/items/${cite.item}`} className={className} title={`Open ${cite.source_file}`}>
        {children}
      </Link>
    );
  return (
    <button type="button" className={className} onClick={() => openSource(cite.source_file)} title={`Open ${cite.source_file}`}>
      {children}
    </button>
  );
}

export function SourceViewerProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<SourceState | null>(null);

  const openSource = useCallback((path: string) => {
    setState({ path, loading: true, viewable: true });
    fetch(`/api/source?path=${encodeURIComponent(path)}`)
      .then(async (res) => {
        const body = await res.json().catch(() => ({}));
        if (!res.ok) {
          setState({
            path,
            loading: false,
            viewable: body?.viewable !== false,
            error: body?.error || `Could not open source (${res.status}).`,
          });
          return;
        }
        setState({ path, loading: false, viewable: true, text: body.text });
      })
      .catch(() => {
        setState({ path, loading: false, viewable: true, error: "Could not reach the source viewer." });
      });
  }, []);

  const close = useCallback(() => setState(null), []);

  useEffect(() => {
    if (!state) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [state, close]);

  return (
    <Ctx.Provider value={{ openSource }}>
      {children}
      {state && (
        <div className={styles.overlay} onClick={close} role="dialog" aria-modal="true" aria-label={`Source: ${state.path}`}>
          <div className={styles.panel} onClick={(e) => e.stopPropagation()}>
            <header className={styles.head}>
              <h2 className={styles.title}>
                {state.path.split("/").pop()}
                <code className={styles.path}>{state.path}</code>
              </h2>
              <button className={styles.close} onClick={close} autoFocus>
                Close
              </button>
            </header>
            <div className={styles.body}>
              {state.loading && <p className={styles.muted}>Loading source…</p>}
              {state.error && (
                <div className={styles.notice}>
                  <p>{state.error}</p>
                  {!state.viewable && (
                    <p className={styles.muted}>
                      This file (a PDF, table or image) can’t be shown here. Its evidence is in the
                      answer itself: the quoted passage, or the query and rows behind a figure.
                    </p>
                  )}
                </div>
              )}
              {state.text !== undefined &&
                (/\.md$/i.test(state.path) ? (
                  <div className={styles.md}>
                    <ReactMarkdown remarkPlugins={[remarkGfm]}>{state.text}</ReactMarkdown>
                  </div>
                ) : (
                  <pre className={styles.text}>{state.text}</pre>
                ))}
            </div>
          </div>
        </div>
      )}
    </Ctx.Provider>
  );
}
