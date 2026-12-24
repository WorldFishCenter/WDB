"use client";

import { useId, useState } from "react";
import { Section } from "@/components/page/Page";
import { useDebouncedQuery } from "@/components/useBackgroundAction";
import { asOf } from "@/lib/answerFormat";
import { linkableThings, when, type CuratedInput, type Item, type Link, type Thing } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "./items.module.scss";

/** Dataset grain line: view, confirm WDB's draft, or rewrite as a real-world subject. */
export function GrainSection({ item, canEdit, busy, onSave }: {
  item: Item;
  canEdit: boolean;
  busy: boolean;
  onSave: (grain: string) => Promise<unknown>;
}) {
  const [draft, setDraft] = useState<string | null>(null);

  return (
    <Section id="grain" title="What one row records">
      {draft !== null ? (
        <div>
          <label className={s.label} htmlFor="grain-line">
            One row is
            <span className={s.labelHint}>
              A real-world subject, such as “one catch item of a trip”. Never the table’s shape.
            </span>
          </label>
          <input id="grain-line" className={`${s.field} ${s.fieldSans}`} value={draft}
            onChange={(e) => setDraft(e.target.value)} />
          <div className={x.actions}>
            <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy || !draft.trim()}
              onClick={() => void onSave(draft).then(() => setDraft(null))}>
              Save
            </button>
            <button type="button" className={s.btn} onClick={() => setDraft(null)}>Cancel</button>
          </div>
        </div>
      ) : (
        <ul className={x.rows}>
          <li>
            <span className={x.grow}>
              {item.grain ? <>One row is <b>{item.grain}</b></> : "WDB has not said yet."}
            </span>
            {item.grain && (
              <span className={x.tag}>{item.grain_by ? `confirmed by ${item.grain_by}` : "drafted by WDB"}</span>
            )}
            {canEdit && item.grain && !item.grain_by && (
              <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                onClick={() => void onSave(item.grain!)}>
                Confirm
              </button>
            )}
            {canEdit && (
              <button type="button" className={`${s.btn} ${s.small}`} onClick={() => setDraft(item.grain ?? "")}>
                {item.grain ? "Edit" : "Write it"}
              </button>
            )}
          </li>
        </ul>
      )}
    </Section>
  );
}

const CHECKED: Record<string, string> = {
  unchanged: "unchanged",
  changed: "it had changed, so WDB read the new version",
  failed: "WDB could not reach it",
};

/** What the item's content is now, the versions it replaced, and how a link is kept current. */
export function VersionsSection({ item, revise }: { item: Item; revise: boolean }) {
  const read = item.received || item.history[0].at;
  const check = item.refresh;
  return (
    <Section id="versions" title="Versions"
      hint={item.url
        ? "The weekly check asks the link whether it changed, and WDB reads it again only if it did."
        : revise && "A new version replaces the file in answers. Earlier versions stay listed here, and connections people added stay."}>
      <ul className={s.history}>
        <li>
          <time dateTime={read}>{when(read)}</time>
          <span>
            This version · as of {asOf(item.as_of)}
            {check.at ? (
              <span className={s.historyNote}>
                Last checked {when(check.at)}: {CHECKED[check.outcome ?? ""] ?? check.outcome}
                {check.outcome === "failed" && check.note ? ` (${check.note})` : "."}
              </span>
            ) : item.url && <span className={s.historyNote}>Not checked since WDB read it.</span>}
          </span>
        </li>
        {[...item.versions].reverse().map((v) => (
          <li key={v.received}>
            <time dateTime={v.received}>{when(v.received)}</time>
            <span>
              Earlier version{v.source_date ? ` · as of ${asOf(v.source_date.slice(0, 10))}` : ""}
              <span className={s.historyNote}>Replaced {when(v.replaced)}; no longer used in answers.</span>
            </span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

/** A connection a person adds or edits: two things WDB knows, how they relate, and why. */
export function LinkForm({ itemId, things, link, busy, onSave, onCancel }: {
  itemId: string;
  things: Record<string, Thing>;
  link: Link | null;
  busy: boolean;
  onSave: (link: CuratedInput) => void;
  onCancel: () => void;
}) {
  const [subject, setSubject] = useState<Thing | null>(link ? things[link.subject] ?? null : null);
  const [object, setObject] = useState<Thing | null>(link ? things[link.object] ?? null : null);
  const [relation, setRelation] = useState(link?.relation ?? "");
  const [note, setNote] = useState(link?.note ?? "");
  const ready = subject && object && subject.id !== object.id && relation.trim() && note.trim();
  return (
    <section className={`${s.notice} ${s.noticeAfter}`} aria-labelledby="link-form">
      <strong id="link-form">{link ? "Edit this connection" : "Add a connection"}</strong>
      <p>Say how two things relate when this item does not say it in words. Answers cite it with your name.</p>
      <ThingPicker itemId={itemId} label="From" value={subject} onChange={setSubject} />
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="link-relation">
          Relation
          <span className={s.labelHint}>In plain words, such as “works in” or “funds”; “part of” from a project to the project it belongs to. Never a file’s shape or format.</span>
        </label>
        <input id="link-relation" className={`${s.field} ${s.fieldSans}`} value={relation}
          list="link-relations" onChange={(e) => setRelation(e.target.value)} />
        <datalist id="link-relations"><option value="part of" /></datalist>
      </div>
      <ThingPicker itemId={itemId} label="To" value={object} onChange={setObject} />
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="link-note">
          Why
          <span className={s.labelHint}>What you know that makes this true. Readers see it with the link.</span>
        </label>
        <textarea id="link-note" className={`${s.field} ${s.fieldSans}`} rows={3} value={note}
          onChange={(e) => setNote(e.target.value)} />
      </div>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy || !ready}
          onClick={() => ready && onSave({ subject: subject.id, relation, object: object.id, note })}>
          Save
        </button>
        <button type="button" className={s.btn} onClick={onCancel}>Cancel</button>
      </div>
    </section>
  );
}

/** Pick a thing every reader of the item may read: debounced so typing sends one search. */
function ThingPicker({ itemId, label, value, onChange }: {
  itemId: string;
  label: string;
  value: Thing | null;
  onChange: (t: Thing | null) => void;
}) {
  const [q, setQ] = useState("");
  const found = useDebouncedQuery<Thing[]>(q, (term) => linkableThings(itemId, term), [], 200);
  const field = useId();
  const options = value && !found.some((t) => t.id === value.id) ? [value, ...found] : found;
  return (
    <div className={s.formGroup}>
      <label className={s.label} htmlFor={field}>
        {label}
        <span className={s.labelHint}>Type to search what WDB knows; empty shows this item’s things.</span>
      </label>
      <input id={field} className={`${s.field} ${s.fieldSans}`} value={q} placeholder="Search by name"
        onChange={(e) => setQ(e.target.value)} />
      <select aria-label={`${label}: choose a thing`} className={s.select} value={value?.id ?? ""}
        onChange={(e) => onChange(options.find((t) => t.id === e.target.value) ?? null)}>
        <option value="">{options.length ? "Choose…" : "Nothing found"}</option>
        {options.map((t) => (
          <option key={t.id} value={t.id}>{t.name} · {t.category}</option>
        ))}
      </select>
    </div>
  );
}
