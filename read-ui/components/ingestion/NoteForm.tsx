"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { previewNote } from "@/lib/ingestion/api";
import {
  countGaps,
  fromEditable,
  isPlaceholder,
  plainDomain,
  summaryUnreviewed,
  toEditable,
  withoutRemark,
} from "@/lib/ingestion/gaps";
import type { DraftedNote, Provenance } from "@/lib/ingestion/types";
import s from "./ingest.module.scss";

/**
 * The working copy of a drafted note. Edits stay local until saved (polling never clobbers what
 * someone is typing); placeholders show as empty fields to fill; `result` is what would be saved.
 */
export function useNoteDraft(note: DraftedNote | null) {
  const [edited, setEdited] = useState<DraftedNote | null>(() => (note ? toEditable(note) : null));
  const [dirty, setDirty] = useState(false);
  const [summaryConfirmed, setSummaryConfirmed] = useState(false);
  const key = useMemo(() => JSON.stringify(note), [note]);
  const lastKey = useRef(key);

  useEffect(() => {
    if (!dirty && key !== lastKey.current) {
      lastKey.current = key;
      setEdited(note ? toEditable(note) : null);
      setSummaryConfirmed(false);
    }
  }, [key, dirty, note]);

  const result = note && edited ? fromEditable(edited, note, summaryConfirmed) : null;
  return {
    edited,
    dirty,
    result,
    summaryConfirmed,
    gaps: result ? countGaps(result) : 0,
    update: (patch: Partial<DraftedNote>) => {
      setEdited((prev) => (prev ? { ...prev, ...patch } : prev));
      setDirty(true);
    },
    confirmSummary: () => {
      setSummaryConfirmed(true);
      setDirty(true);
    },
    saved: () => setDirty(false),
  };
}

/**
 * The note that will sit beside the file in the knowledge base, shown as the reader will see it,
 * or as a form when it is the viewer's turn to edit. The parts the draft left as placeholders are
 * marked "To fill in"; the file-wiring details sit under "More about this note".
 */
export function NoteForm({
  note,
  edited,
  editable,
  provenance,
  update,
  summaryConfirmed,
  confirmSummary,
}: {
  note: DraftedNote;
  edited: DraftedNote;
  editable: boolean;
  provenance: Provenance;
  update: (patch: Partial<DraftedNote>) => void;
  summaryConfirmed: boolean;
  confirmSummary: () => void;
}) {
  const tabular = note.template === "A";
  const grainGap = tabular && isPlaceholder(note.grain) && !(edited.grain ?? "").trim();
  const summaryGap = summaryUnreviewed(edited.summary, note.summary, summaryConfirmed);
  const columnGaps = (edited.columns ?? []).filter((c, i) => !c.meaning.trim() && isPlaceholder(note.columns?.[i]?.meaning)).length;
  const conceptsGap = !tabular && (edited.keyConcepts ?? []).length === 0;

  return (
    <div>
      <Section
        title="Summary"
        gap={summaryGap ? "Check this" : undefined}
        help={
          editable
            ? summaryGap
              ? "We drafted this from the file itself. Rewrite it in a sentence or two, or confirm it reads right."
              : "Say in a sentence or two what this file is."
            : undefined
        }
      >
        {editable ? (
          <>
            <textarea
              className={`${s.field} ${summaryGap ? s.fieldGap : ""}`}
              value={edited.summary}
              rows={3}
              onChange={(e) => update({ summary: e.target.value })}
              aria-label="Summary"
            />
            {summaryGap && (
              <button type="button" className={`${s.textBtn} ${s.confirm}`} onClick={confirmSummary}>
                It reads right
              </button>
            )}
          </>
        ) : (
          <p className={s.prose}>{withoutRemark(edited.summary)}</p>
        )}
      </Section>

      {tabular ? (
        <>
          <Section
            title="What one row is"
            gap={grainGap ? "To fill in" : undefined}
            help={editable ? "Describe one row in plain words, for example “one harvest from one plot on one date”." : undefined}
          >
            {editable ? (
              <textarea
                className={`${s.field} ${grainGap ? s.fieldGap : ""}`}
                value={edited.grain ?? ""}
                rows={2}
                placeholder="One row = …"
                onChange={(e) => update({ grain: e.target.value })}
                aria-label="What one row is"
              />
            ) : grainGap ? (
              <p className={s.missingText}>Not filled in yet</p>
            ) : (
              <p className={s.prose}>{edited.grain}</p>
            )}
          </Section>

          <Section
            title="Columns"
            gap={columnGaps > 0 ? `${columnGaps} to describe` : undefined}
            help={editable ? "The values were read from the file. Say what each column means." : undefined}
          >
            {(edited.columns ?? []).length === 0 ? (
              <p className={s.missingText}>No columns could be read. See the notes under “More about this note”.</p>
            ) : (
              <table className={s.colTable}>
                <thead>
                  <tr>
                    <th>Column</th>
                    <th>What it means</th>
                    <th>Values found</th>
                  </tr>
                </thead>
                <tbody>
                  {(edited.columns ?? []).map((c, i) => {
                    const gap = !c.meaning.trim() && isPlaceholder(note.columns?.[i]?.meaning);
                    return (
                      <tr key={i}>
                        <td>
                          <code>{c.name}</code>
                        </td>
                        <td>
                          {editable ? (
                            <input
                              className={`${s.field} ${gap ? s.fieldGap : ""}`}
                              value={c.meaning}
                              placeholder={`What does ${c.name} mean?`}
                              aria-label={`What ${c.name} means`}
                              onChange={(e) =>
                                update({
                                  columns: (edited.columns ?? []).map((x, j) => (j === i ? { ...x, meaning: e.target.value } : x)),
                                })
                              }
                            />
                          ) : gap ? (
                            <span className={s.missingText}>Not described</span>
                          ) : (
                            c.meaning
                          )}
                        </td>
                        <td className={s.colValues}>{plainDomain(c.domain)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </Section>
        </>
      ) : (
        <Section
          title="What it is about"
          gap={conceptsGap ? "To fill in" : undefined}
          help={editable ? "One topic, place, method or organisation per line." : undefined}
        >
          {editable ? (
            <textarea
              className={`${s.field} ${conceptsGap ? s.fieldGap : ""}`}
              value={(edited.keyConcepts ?? []).join("\n")}
              rows={4}
              placeholder="One per line, for example: Pond aquaculture"
              onChange={(e) => update({ keyConcepts: e.target.value.split("\n") })}
              aria-label="What it is about"
            />
          ) : conceptsGap ? (
            <p className={s.missingText}>Not filled in yet</p>
          ) : (
            <ul className={s.list}>
              {(edited.keyConcepts ?? []).map((k, i) => (
                <li key={i}>{k}</li>
              ))}
            </ul>
          )}
        </Section>
      )}

      <details className={s.more}>
        <summary>
          More about this note
          <span className={s.summaryHint}>title, related files{tabular ? ", caveats" : ""}, the file itself</span>
        </summary>
        <div className={s.moreBody}>
          <Section title="Title" help={editable ? "The note’s heading. Usually right as drafted." : undefined}>
            {editable ? (
              <input
                className={`${s.field} ${s.fieldSans}`}
                value={edited.title}
                onChange={(e) => update({ title: e.target.value })}
                aria-label="Note title"
              />
            ) : (
              <p className={s.prose}>{edited.title}</p>
            )}
          </Section>

          <Section
            title="Related files"
            help="Other files in the knowledge base this one relates to, one per line. Links to other initiatives are what connect the knowledge base."
          >
            {editable ? (
              <textarea
                className={`${s.field} ${s.fieldSans}`}
                value={edited.relatedFiles.join("\n")}
                rows={3}
                placeholder="peskas_about.md (the initiative it belongs to)"
                onChange={(e) => update({ relatedFiles: e.target.value.split("\n") })}
                aria-label="Related files"
              />
            ) : edited.relatedFiles.length ? (
              <ul className={s.list}>
                {edited.relatedFiles.map((f, i) => (
                  <li key={i}>{f}</li>
                ))}
              </ul>
            ) : (
              <p className={s.missingText}>None listed</p>
            )}
          </Section>

          {tabular && (editable || edited.notesCaveats) && (
            <Section title="Notes and caveats">
              {editable ? (
                <textarea
                  className={`${s.field} ${s.fieldSans}`}
                  value={edited.notesCaveats ?? ""}
                  rows={2}
                  onChange={(e) => update({ notesCaveats: e.target.value })}
                  aria-label="Notes and caveats"
                />
              ) : (
                <p className={s.prose}>{edited.notesCaveats}</p>
              )}
            </Section>
          )}

          <FilePreview note={fromEditable(edited, note, summaryConfirmed)} provenance={provenance} />
        </div>
      </details>
    </div>
  );
}

function Section({
  title,
  gap,
  help,
  children,
}: {
  title: string;
  gap?: string;
  help?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={s.noteSection}>
      <h3 className={s.noteHead}>
        {title}
        {gap && <span className={s.gapTag}>{gap}</span>}
      </h3>
      {help && <p className={s.noteHelp}>{help}</p>}
      {children}
    </section>
  );
}

/** The exact Markdown file that will be written, rendered by wdb_ingest (one serializer, server-side). */
function FilePreview({ note, provenance }: { note: DraftedNote; provenance: Provenance }) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const payload = JSON.stringify({ note, provenance });

  useEffect(() => {
    if (!open) return;
    let alive = true;
    setError(null);
    const { note: n, provenance: p } = JSON.parse(payload) as { note: DraftedNote; provenance: Provenance };
    previewNote(n, p)
      .then((md) => alive && setText(md))
      .catch((e) => alive && setError((e as Error).message || "The preview could not be made."));
    return () => {
      alive = false;
    };
  }, [open, payload]);

  return (
    <section className={s.noteSection}>
      <h3 className={s.noteHead}>The note file</h3>
      <p className={s.noteHelp}>
        Exactly what will be saved next to the file.{" "}
        <button type="button" className={s.textBtn} onClick={() => setOpen((v) => !v)} aria-expanded={open}>
          {open ? "Hide it" : "Show it"}
        </button>
      </p>
      {open && (error ? <p className={s.missingText}>{error}</p> : <pre className={s.source}>{text ?? "Preparing…"}</pre>)}
    </section>
  );
}
