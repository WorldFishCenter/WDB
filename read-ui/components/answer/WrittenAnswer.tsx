"use client";

import { createContext, useContext, useLayoutEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Claim, CitationB } from "@/lib/contract";
import { isCitationB } from "@/lib/contract";
import {
  citedNumbers,
  cleanQuote,
  fileName,
  linkCitations,
  marginEntries,
  parseCiteHref,
  stackNotes,
} from "@/lib/answerFormat";
import { SourceLink, useSourceViewer } from "../source/SourceViewerProvider";
import { useExploration } from "@/lib/exploration";
import s from "./answer.module.scss";

/**
 * The document-grounded answer (Mode B): the synthesised Markdown rendered as prose, its `[n]`
 * markers drawn as passage markers, and each passage's verbatim quote set in the margin beside
 * the line that first cites it (a later section's first citation gets a compact pointer back).
 * On narrow screens the margin folds away and a tapped marker opens its note inline instead.
 * Passages the text never cites still appear, after the prose.
 */
export function WrittenAnswer({ claims }: { claims: Claim[] }) {
  return (
    <>
      {claims.map((claim, i) => (
        <OneAnswer key={i} claim={claim} scope={`b${i}`} />
      ))}
    </>
  );
}

interface CiteState {
  scope: string;
  passages: CitationB[];
  active: number | null;
  open: Set<string>;
  focus: (n: number | null) => void;
  toggle: (id: string) => void;
}

const CiteCtx = createContext<CiteState | null>(null);

// Stable renderer types, so hovering a marker never remounts the prose or its notes.
const MD_COMPONENTS: Components = { a: MarkdownLink };

function OneAnswer({ claim, scope }: { claim: Claim; scope: string }) {
  const passages = useMemo(() => claim.citations.filter(isCitationB), [claim]);
  const markdown = useMemo(() => linkCitations(claim.text, passages.length), [claim.text, passages.length]);
  const entries = useMemo(() => marginEntries(markdown), [markdown]);
  const cited = useMemo(() => citedNumbers(claim.text, passages.length), [claim.text, passages.length]);
  const uncited = passages.map((_, i) => i + 1).filter((n) => !cited.includes(n));

  const [active, setActive] = useState<number | null>(null);
  const [open, setOpen] = useState<Set<string>>(() => new Set()); // inline notes opened on narrow screens
  const { highlightNodes, clearHighlight } = useExploration();

  const ctx = useMemo<CiteState>(
    () => ({
      scope,
      passages,
      active,
      open,
      focus: (n) => {
        setActive(n);
        if (n === null) clearHighlight();
        else highlightNodes(passages[n - 1]?.nodes ?? []);
      },
      toggle: (id) =>
        setOpen((prev) => {
          const next = new Set(prev);
          if (next.has(id)) next.delete(id);
          else next.add(id);
          return next;
        }),
    }),
    [scope, passages, active, open, highlightNodes, clearHighlight],
  );

  return (
    <CiteCtx.Provider value={ctx}>
      <MarginLayout entries={entries} scope={scope}>
        <div className={s.prose}>
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD_COMPONENTS}>
            {markdown}
          </ReactMarkdown>
        </div>
        {uncited.length > 0 && (
          <>
            <p className={s.alsoTitle}>
              {cited.length > 0 ? "Also retrieved for this answer" : "Passages behind this answer"}
            </p>
            {uncited.map((n) => (
              <PassageNote key={n} id={`${scope}-${n}-x`} n={n} variant="static" />
            ))}
          </>
        )}
      </MarginLayout>
    </CiteCtx.Provider>
  );
}

/**
 * The prose row with its margin. Each margin note is placed at the height of the marker it
 * belongs to, nudged down only to clear the note above, and the stack is pulled up so it ends
 * with the prose rather than leaving a gap below it. Re-measured whenever anything resizes.
 */
function MarginLayout({
  entries,
  scope,
  children,
}: {
  entries: { n: number; occurrence: number; compact: boolean }[];
  scope: string;
  children: React.ReactNode;
}) {
  const rowRef = useRef<HTMLDivElement>(null);
  const mainRef = useRef<HTMLDivElement>(null);
  const noteRefs = useRef<(HTMLElement | null)[]>([]);
  const [layout, setLayout] = useState<{ tops: number[]; end: number } | null>(null);

  useLayoutEffect(() => {
    const row = rowRef.current;
    const main = mainRef.current;
    if (!row || !main) return;

    const measure = () => {
      const rowTop = row.getBoundingClientRect().top;
      const anchors = entries.map((e) => {
        const marker = row.querySelector(`[data-cite="${scope}-${e.n}-${e.occurrence}"]`);
        return marker ? marker.getBoundingClientRect().top - rowTop - 2 : 0;
      });
      const heights = entries.map((_, i) => noteRefs.current[i]?.offsetHeight ?? 0);
      const next = stackNotes(anchors, heights, main.offsetHeight);
      setLayout((prev) =>
        prev && prev.end === next.end && prev.tops.every((t, i) => t === next.tops[i]) ? prev : next,
      );
    };

    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(main);
    noteRefs.current.forEach((el) => el && ro.observe(el));
    return () => ro.disconnect();
  }, [entries, scope]);

  return (
    <div className={s.row} ref={rowRef} style={layout ? { minHeight: layout.end } : undefined}>
      <div className={s.main} ref={mainRef}>
        {children}
      </div>
      <aside className={`${s.side} ${s.marginLayer}`} aria-label="Quoted passages">
        {entries.map((e, i) => (
          <PassageNote
            key={`${e.n}-${e.occurrence}`}
            noteRef={(el) => {
              noteRefs.current[i] = el;
            }}
            id={`${scope}-${e.n}-m${e.occurrence}`}
            n={e.n}
            variant={e.compact ? "compact" : "margin"}
            top={layout?.tops[i]}
          />
        ))}
      </aside>
    </div>
  );
}

function MarkdownLink({ href, children, node: _node, ...rest }: React.ComponentProps<"a"> & { node?: unknown }) {
  const ctx = useContext(CiteCtx);
  const cite = parseCiteHref(href);
  const passage = cite && ctx ? ctx.passages[cite.n - 1] : undefined;

  if (!cite || !ctx || !passage) {
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" {...rest}>
        {children}
      </a>
    );
  }

  const { n, occurrence } = cite;
  const id = `${ctx.scope}-${n}-${occurrence}`;
  const isOpen = ctx.open.has(id);
  return (
    <>
      <button
        type="button"
        data-cite={id}
        className={`${s.cite} ${ctx.active === n ? s.citeActive : ""}`}
        aria-label={`Passage ${n}, ${passage.title || fileName(passage.source_file)}`}
        aria-expanded={isOpen}
        aria-controls={id}
        onMouseEnter={() => ctx.focus(n)}
        onMouseLeave={() => ctx.focus(null)}
        onFocus={() => ctx.focus(n)}
        onBlur={() => ctx.focus(null)}
        onClick={() => ctx.toggle(id)}
      >
        {n}
      </button>
      <PassageNote id={id} n={n} variant="inline" open={isOpen} />
    </>
  );
}

type Variant = "margin" | "compact" | "inline" | "static";

function PassageNote({
  id,
  n,
  variant,
  open = false,
  top,
  noteRef,
}: {
  id: string;
  n: number;
  variant: Variant;
  open?: boolean;
  top?: number;
  noteRef?: (el: HTMLElement | null) => void;
}) {
  const ctx = useContext(CiteCtx)!;
  const { openSource } = useSourceViewer();
  const [full, setFull] = useState(false);
  const passage = ctx.passages[n - 1];
  const quote = cleanQuote(passage.quote);
  const long = quote.length > 240;
  const compact = variant === "compact";
  const cls = [
    s.note,
    s[`note_${variant}`],
    open ? s.noteOpen : "",
    ctx.active === n ? s.noteActive : "",
  ].join(" ");

  const body = (
    <>
      <span className={s.noteHead}>
        <span className={s.noteNum}>{n}</span>
        <SourceLink cite={passage} className={s.noteFile}>
          {passage.title || fileName(passage.source_file)}
        </SourceLink>
        {!compact && passage.location && <span className={s.noteLoc}>{passage.location}</span>}
      </span>
      {compact ? (
        <span className={s.noteBack}>
          <button
            type="button"
            className={s.linkBtn}
            onClick={() => {
              document.getElementById(`${ctx.scope}-${n}-m0`)?.scrollIntoView({ block: "center", behavior: "smooth" });
              ctx.focus(n);
            }}
          >
            Quoted above
          </button>
        </span>
      ) : (
        <>
          {quote && <span className={`${s.noteQuote} ${full ? s.noteQuoteOpen : ""}`}>“{quote}”</span>}
          {(long || (passage.note && passage.note !== passage.source_file)) && (
            <span className={s.noteActions}>
              {long && (
                <button type="button" className={s.linkBtn} onClick={() => setFull((v) => !v)} aria-expanded={full}>
                  {full ? "Show less" : "Show full passage"}
                </button>
              )}
              {passage.note && passage.note !== passage.source_file && (
                <button type="button" className={s.linkBtn} onClick={() => openSource(passage.note)}>
                  Context note
                </button>
              )}
            </span>
          )}
        </>
      )}
    </>
  );

  const hover = { onMouseEnter: () => ctx.focus(n), onMouseLeave: () => ctx.focus(null) };

  // Inline notes live inside the paragraph that cites them, so they are spans; margin notes are
  // positioned in the margin column.
  return variant === "inline" ? (
    <span id={id} className={cls} role="note" {...hover}>
      {body}
    </span>
  ) : (
    <div
      id={id}
      ref={noteRef}
      className={cls}
      role="note"
      style={variant === "margin" || variant === "compact" ? { top: top ?? 0, visibility: top === undefined ? "hidden" : undefined } : undefined}
      {...hover}
    >
      {body}
    </div>
  );
}
