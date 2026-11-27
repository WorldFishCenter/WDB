"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { previewNote } from "@/lib/ingestion/api";
import type { ColumnEntry, DraftedNote, Provenance } from "@/lib/ingestion/types";
import s from "./ingestion.module.scss";

/**
 * Renders the drafted companion note in the PROTOCOL §6 shape, read-only or editable.
 *
 * Edits are buffered locally with explicit Save / Discard actions so typing never fires
 * per-keystroke PATCH requests or floods curator-override history in SQLite, and background
 * polling never clobbers unsaved typing. The Markdown tab previews canonical output directly
 * from `wdb_ingest`'s `POST /preview` (`notes.py::note_to_markdown`).
 */
export function NoteEditor({
  note,
  provenance,
  editable = false,
  onSave,
  onDirtyChange,
}: {
  note: DraftedNote;
  provenance: Provenance;
  editable?: boolean;
  onSave?: (next: DraftedNote) => Promise<boolean>;
  onDirtyChange?: (dirty: boolean) => void;
}) {
  const [view, setView] = useState<"structured" | "markdown">("structured");
  const [draft, setDraft] = useState<DraftedNote>(note);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [markdown, setMarkdown] = useState<string | null>(null);
  const [mdError, setMdError] = useState<string | null>(null);

  const noteKey = useMemo(() => JSON.stringify(note), [note]);
  const lastNoteKey = useRef(noteKey);

  // Sync from server note only when its actual content changed and the user has no unsaved edits.
  useEffect(() => {
    if (!dirty && noteKey !== lastNoteKey.current) {
      lastNoteKey.current = noteKey;
      setDraft(note);
    }
  }, [note, noteKey, dirty]);

  useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);

  const previewKey = useMemo(() => JSON.stringify({ draft, provenance }), [draft, provenance]);
  const previewPayloadRef = useRef({ draft, provenance });
  previewPayloadRef.current = { draft, provenance };

  // Fetch canonical markdown from Python only when viewing Markdown and content actually changed
  // (immune to 2.5s poll object-reference churn; keeps existing preview visible without flashing).
  useEffect(() => {
    if (view !== "markdown") return;
    let alive = true;
    setMdError(null);
    const { draft: d, provenance: p } = previewPayloadRef.current;
    previewNote(d, p)
      .then((md) => {
        if (alive) setMarkdown(md);
      })
      .catch((e) => {
        if (alive) setMdError((e as Error).message || "Could not render preview.");
      });
    return () => {
      alive = false;
    };
  }, [view, previewKey]);

  const set = (patch: Partial<DraftedNote>) => {
    setDraft((prev) => ({ ...prev, ...patch }));
    setDirty(true);
  };

  async function handleSave() {
    if (!onSave) return;
    setSaving(true);
    const cleaned: DraftedNote = {
      ...draft,
      keyConcepts: draft.keyConcepts?.map((l) => l.trim()).filter(Boolean),
      relatedFiles: draft.relatedFiles.map((l) => l.trim()).filter(Boolean),
    };
    const ok = await onSave(cleaned);
    setSaving(false);
    if (ok) {
      setDraft(cleaned);
      setDirty(false);
    }
  }

  function handleDiscard() {
    setDraft(note);
    setDirty(false);
  }

  return (
    <div className={s.note}>
      <div className={s.btnRow} style={{ justifyContent: "space-between", marginBottom: "var(--wf-space-4)" }}>
        <span className={s.noteFile}>📄 {draft.filename}</span>
        <div className={s.viewToggle}>
          <button
            className={`${s.viewToggleBtn} ${view === "structured" ? s.viewToggleActive : ""}`}
            onClick={() => setView("structured")}
          >
            Structured
          </button>
          <button
            className={`${s.viewToggleBtn} ${view === "markdown" ? s.viewToggleActive : ""}`}
            onClick={() => setView("markdown")}
          >
            Markdown
          </button>
        </div>
      </div>

      {view === "markdown" ? (
        mdError ? (
          <div className={`${s.notice} ${s.noticeRejected}`}>
            <span className={s.noticeIcon}>⚠</span>
            <div>
              <div className={s.noticeTitle}>Markdown preview unavailable</div>
              <div className={s.noticeBody}>{mdError}</div>
            </div>
          </div>
        ) : markdown === null ? (
          <div className={s.empty}>Rendering canonical markdown…</div>
        ) : (
          <pre className={s.markdown}>{markdown}</pre>
        )
      ) : (
        <>
          {/* Title */}
          {editable ? (
            <div className={s.field}>
              <label className={s.label}>
                Title <span className={s.labelHint}>(the note’s # heading)</span>
              </label>
              <input
                className={`${s.input} ${s.inputMono}`}
                value={draft.title}
                onChange={(e) => set({ title: e.target.value })}
              />
            </div>
          ) : (
            <div className={s.noteTitle}># {draft.title}</div>
          )}

          {/* Summary */}
          <Section label="Summary">
            {editable ? (
              <textarea
                className={s.textarea}
                value={draft.summary}
                onChange={(e) => set({ summary: e.target.value })}
              />
            ) : (
              <p className={s.noteText}>{draft.summary}</p>
            )}
          </Section>

          {draft.template === "A" ? (
            <>
              <Section label="Grain — what one row is (domain terms)">
                {editable ? (
                  <textarea
                    className={s.textarea}
                    value={draft.grain ?? ""}
                    onChange={(e) => set({ grain: e.target.value })}
                  />
                ) : (
                  <p className={s.noteText}>{draft.grain}</p>
                )}
              </Section>

              <Section label="Columns — meaning + value domain">
                <ColumnsEditor
                  columns={draft.columns ?? []}
                  editable={editable}
                  onChange={(columns) => set({ columns })}
                />
              </Section>
            </>
          ) : (
            <Section label="Key concepts / entities">
              <LinesEditor
                lines={draft.keyConcepts ?? []}
                editable={editable}
                placeholder="One concept, region, method, or entity per line"
                onChange={(keyConcepts) => set({ keyConcepts })}
              />
            </Section>
          )}

          <Section label="Related files — the wiring (cross-initiative links first)">
            <LinesEditor
              lines={draft.relatedFiles}
              editable={editable}
              mono
              placeholder="one related file per line — e.g. ../peskas/peskas_about.md (how it relates)"
              onChange={(relatedFiles) => set({ relatedFiles })}
            />
          </Section>

          {draft.template === "A" && (draft.notesCaveats || editable) && (
            <Section label="Notes / caveats">
              {editable ? (
                <textarea
                  className={s.textarea}
                  value={draft.notesCaveats ?? ""}
                  onChange={(e) => set({ notesCaveats: e.target.value })}
                />
              ) : (
                <p className={s.noteText}>{draft.notesCaveats}</p>
              )}
            </Section>
          )}
        </>
      )}

      {editable && dirty && onSave && (
        <div className={`${s.btnRow} ${s.blockGapSm}`}>
          <button className={`${s.btn} ${s.btnPrimary} ${s.btnSm}`} disabled={saving} onClick={handleSave}>
            {saving ? "Saving…" : "Save changes"}
          </button>
          <button className={`${s.btn} ${s.btnGhost} ${s.btnSm}`} disabled={saving} onClick={handleDiscard}>
            Discard
          </button>
          <span className={s.muted} style={{ fontSize: "var(--wf-text-caption)" }}>
            Unsaved edits — save before approving.
          </span>
        </div>
      )}
    </div>
  );
}

function Section({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className={s.noteSection}>
      <div className={s.noteH}>{label}</div>
      {children}
    </div>
  );
}

/**
 * Editable list of plain lines (key concepts, related files). Preserves raw newlines while
 * typing so pressing Enter works normally; blank lines are trimmed when saving.
 */
function LinesEditor({
  lines,
  editable,
  mono,
  placeholder,
  onChange,
}: {
  lines: string[];
  editable: boolean;
  mono?: boolean;
  placeholder?: string;
  onChange: (lines: string[]) => void;
}) {
  if (editable) {
    return (
      <textarea
        className={`${s.textarea} ${mono ? s.inputMono : ""}`}
        value={lines.join("\n")}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value.split("\n"))}
      />
    );
  }
  return (
    <ul className={s.bullets}>
      {lines.map((l, i) => (
        <li key={i} className={mono ? s.relatedItem : undefined}>
          {l}
        </li>
      ))}
    </ul>
  );
}

/** Editable Template-A columns — name / meaning / value domain per row. */
function ColumnsEditor({
  columns,
  editable,
  onChange,
}: {
  columns: ColumnEntry[];
  editable: boolean;
  onChange: (cols: ColumnEntry[]) => void;
}) {
  if (!editable) {
    return (
      <div className={s.columns}>
        {columns.map((c, i) => (
          <div key={i} className={s.colRow}>
            <span className={s.colName}>{c.name}</span>
            <span className={s.colMeaning}>{c.meaning}</span>
            <span className={s.colDomain}>{c.domain}</span>
          </div>
        ))}
      </div>
    );
  }
  const update = (i: number, patch: Partial<ColumnEntry>) =>
    onChange(columns.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  return (
    <div className={s.columns}>
      {columns.map((c, i) => (
        <div key={i} className={s.colRow}>
          <input
            className={`${s.input} ${s.inputMono}`}
            value={c.name}
            placeholder="column_name"
            onChange={(e) => update(i, { name: e.target.value })}
          />
          <input
            className={s.input}
            value={c.meaning}
            placeholder="plain-English meaning"
            onChange={(e) => update(i, { meaning: e.target.value })}
          />
          <input
            className={s.input}
            value={c.domain}
            placeholder="value domain"
            onChange={(e) => update(i, { domain: e.target.value })}
          />
        </div>
      ))}
    </div>
  );
}
