"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { BrandMark } from "@/components/BrandMark";
import { Icon } from "@/components/Icon";
import { TypePicker } from "@/components/items/TypePicker";
import { Confirm, DELETING } from "@/components/items/Confirm";
import { addFile, addItem, editItem, itemName, moveItem, myItems, sha256, STATE_LABEL, when, type AddInput, type FileSteps, type Item, type ItemType, type Row } from "@/lib/items";
import { admit, FILE_TYPES, MAX_BATCH, parseLinks, readable, sendAll, summary, type Status } from "@/lib/batch";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

type Choice = AddInput["kind"];
const CHOICES: { kind: Choice; label: string }[] = [
  { kind: "file", label: "File" },
  { kind: "link", label: "Link" },
  { kind: "note", label: "Note" },
  { kind: "idea", label: "Idea" },
];

/** A file or link in the list: what it is, and how adding it goes. */
interface Entry {
  key: string;
  name: string;
  send: (share: boolean) => Promise<{ item: Item; new: boolean }>;
  status: Status;
}

const STATUS_LABEL: Record<Status["state"], string> = {
  waiting: "Ready to add",
  adding: "Adding…",
  added: "Added",
  duplicate: "Already in WDB",
  failed: "Not added",
};
const done = (e: Entry) => e.status.state === "added" || e.status.state === "duplicate";
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/** Add files and links (many at once), a note or an idea; private unless the person shares them. Their items below. */
export default function AddPage() {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const progress = useRef<HTMLParagraphElement>(null);
  const [kind, setKind] = useState<Choice>("file");
  const [entries, setEntries] = useState<Entry[]>([]);
  const [leftOut, setLeftOut] = useState<string | null>(null);
  const [links, setLinks] = useState("");
  const [text, setText] = useState("");
  const [share, setShare] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [items, setItems] = useState<Row[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [stale, setStale] = useState(false); // a look again failed while WDB reads an item
  const [deleting, setDeleting] = useState<string | null>(null); // the item whose deletion is being confirmed

  useEffect(() => {
    myItems().then(setItems, (e: Error) => setListError(e.message));
  }, []);

  // While WDB reads an item, look again so its state changes here without a reload.
  const reading = !!items?.some((i) => i.state === "processing");
  useEffect(() => {
    if (!reading) return;
    const timer = setInterval(() => myItems().then((r) => (setItems(r), setStale(false)), () => setStale(true)), 3000);
    return () => clearInterval(timer);
  }, [reading]);

  const retype = (id: string, type: ItemType) => change(() => editItem(id, { type }));

  async function change(run: () => Promise<unknown>) {
    setBusy(true);
    setListError(null);
    try {
      await run();
      setItems(await myItems());
    } catch (e) {
      setListError((e as Error).message);
    }
    setBusy(false);
  }

  const waiting = entries.filter((e) => e.status.state === "waiting");
  const running = entries.some((e) => e.status.state === "adding");
  const room = MAX_BATCH - entries.filter((e) => !done(e)).length;
  const pasted = parseLinks(links);
  const update = (key: string, status: Status) =>
    setEntries((es) => es.map((e) => (e.key === key ? { ...e, status } : e)));

  // Keyed by content: two files with the same content, sent at once, would each pass the
  // server's duplicate check before the other exists, and WDB would hold it twice.
  async function pick(files: File[]) {
    const hashed = await Promise.all(files.map(async (f) => ({ f, hash: await sha256(f) })));
    const r = admit(entries.map((e) => e.key), room, hashed, (h) => h.hash, (h) => readable(h.f.name));
    setLeftOut(r.note);
    setEntries((es) => [...es, ...r.add.map(({ f, hash }): Entry => {
      const steps: FileSteps = {}; // kept across retries
      return { key: hash, name: f.name, send: (sh) => addFile(f, sh, steps), status: { state: "waiting" } };
    })]);
  }

  /** Each on its own request, a few at a time; then the list of the person's items again. */
  async function send(batch: Entry[]) {
    progress.current?.focus();
    await sendAll(batch, (e) => e.send(share), (e, st) => update(e.key, st));
    myItems().then(setItems, (e: Error) => setListError(e.message));
  }

  function addLinks() {
    const r = admit(entries.map((e) => e.key), room, pasted, (u) => u);
    setLeftOut(r.note);
    setLinks(r.over.join("\n")); // what the limit left out stays in the box for next time
    const fresh = r.add.map((url): Entry => ({
      key: url, name: url, send: (sh) => addItem({ kind: "link", share: sh, url }), status: { state: "waiting" },
    }));
    setEntries((es) => [...es, ...fresh]);
    send(fresh);
  }

  const ready = kind === "file" ? waiting.length > 0 : kind === "link" ? pasted.length > 0 && room > 0 : text.trim() !== "";
  const label =
    running ? "Adding…"
    : kind === "file" && waiting.length ? `Add ${plural(waiting.length, "file")}`
    : kind === "link" && pasted.length ? `Add ${plural(Math.min(pasted.length, room), "link")}`
    : busy ? "Adding…" : "Add";

  async function add() {
    if (kind === "file") return send(waiting);
    if (kind === "link") return addLinks();
    setBusy(true);
    setError(null);
    try {
      const input: AddInput = { kind, share, text };
      const { item } = await addItem(input);
      router.push(`/items/${item.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <Header />
      <main className={`${s.page} ${x.narrow}`}>
        <h1 className={s.title}>Add to the brain</h1>
        <p className={s.lead}>A report, a dataset, a link, a note or an idea. WDB summarises and connects it.</p>

        <div className={s.formGroup}>
          <div className={x.choice} role="group" aria-label="What are you adding?">
            {CHOICES.map((c) => (
              <button key={c.kind} type="button" aria-pressed={kind === c.kind} onClick={() => setKind(c.kind)}>
                {c.label}
              </button>
            ))}
          </div>

          {kind === "file" && (
            <>
              <input
                ref={input}
                type="file"
                accept={FILE_TYPES.join(",")}
                multiple
                hidden
                onChange={(e) => {
                  pick(Array.from(e.target.files ?? []));
                  e.target.value = ""; // so choosing the same file again still counts
                }}
              />
              <button
                type="button"
                className={s.drop}
                onClick={() => input.current?.click()}
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => {
                  e.preventDefault();
                  pick(Array.from(e.dataTransfer.files));
                }}
              >
                <Icon name="upload" size={26} />
                <span className={s.dropTitle}>Choose files, or drop them here</span>
                <span className={s.dropHint}>
                  PDF, Word (.docx), Markdown, or one table (.csv, .xlsx) each; up to {MAX_BATCH} at a time
                </span>
              </button>
            </>
          )}

          {kind === "link" && (
            <>
              <label className={s.label} htmlFor="add-url">
                Links
                <span className={s.labelHint}>
                  One per line, up to {MAX_BATCH} at a time. A public web page, or a PDF, Word file or table on the web.
                </span>
              </label>
              <textarea
                id="add-url"
                className={`${s.field} ${s.fieldSans}`}
                rows={4}
                placeholder="https://"
                value={links}
                onChange={(e) => setLinks(e.target.value)}
              />
            </>
          )}

          {(kind === "file" || kind === "link") && (
            <>
              <p role="status" className={s.labelHint}>{leftOut}</p>
              {entries.length > 0 && (
                <ul className={`${x.rows} ${x.batch}`} aria-label="Files and links you are adding">
                  {entries.map((e) => (
                    <li key={e.key}>
                      <span className={x.grow}>
                        {"id" in e.status ? <Link href={`/items/${e.status.id}`}>{e.name}</Link> : <b>{e.name}</b>}
                        {e.status.state === "failed" && <span className={s.labelHint}>{e.status.error}</span>}
                      </span>
                      <span
                        className={`${x.meta} ${e.status.state === "failed" ? s.statusBack : done(e) ? s.statusDone : ""}`}
                      >
                        {e.status.state === "adding" && <span className={s.spinner} aria-hidden="true" />}{" "}
                        {STATUS_LABEL[e.status.state]}
                      </span>
                      {e.status.state === "failed" && (
                        <button type="button" className={`${s.btn} ${s.small}`} aria-label={`Retry ${e.name}`} onClick={() => send([e])}>
                          Retry
                        </button>
                      )}
                      {(e.status.state === "waiting" || e.status.state === "failed") && (
                        <button
                          type="button"
                          className={s.textBtn}
                          aria-label={`Remove ${e.name}`}
                          onClick={() => {
                            setEntries((es) => es.filter((o) => o.key !== e.key));
                            progress.current?.focus(); // the button goes with its row
                          }}
                        >
                          Remove
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </>
          )}

          {(kind === "note" || kind === "idea") && (
            <>
              <label className={s.label} htmlFor="add-text">
                {kind === "note" ? "Your note" : "Your idea"}
                <span className={s.labelHint}>
                  {kind === "note"
                    ? "Something you observed, heard or summarised."
                    : "A proposal or a question worth pursuing. An idea is never used as evidence for a fact."}
                </span>
              </label>
              <textarea
                id="add-text"
                className={s.field}
                rows={8}
                value={text}
                onChange={(e) => setText(e.target.value)}
              />
            </>
          )}

          <label className={x.check}>
            <input type="checkbox" checked={share} disabled={running} onChange={(e) => setShare(e.target.checked)} />
            <span>
              Share with the organisation
              <span className={s.labelHint}>
                {kind === "file" || kind === "link"
                  ? "For every file and link added here. An admin reviews each before everyone can see it. Unshared, only you and the admins can."
                  : "An admin reviews it before everyone can see it. Unshared, only you and the admins can."}
              </span>
            </span>
          </label>

          {error && (
            <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
              <strong>That didn’t go through</strong>
              <p>{error}</p>
            </div>
          )}

          <div className={x.actions}>
            <button type="button" className={`${s.btn} ${s.primary}`} onClick={add} disabled={!ready || busy || running}>
              {label}
            </button>
            {!running && entries.some(done) && (
              <button type="button" className={s.textBtn} onClick={() => setEntries((es) => es.filter((e) => !done(e)))}>
                Clear what was added
              </button>
            )}
            <p ref={progress} tabIndex={-1} role="status" className={x.meta}>
              {summary(entries.map((e) => e.status))}
            </p>
          </div>
        </div>

        <section className={x.section} aria-labelledby="yours">
          <h2 id="yours">Your items</h2>
          {listError && (
            <div className={`${s.notice} ${s.noticeDanger}`} role="alert">
              <strong>{items === null ? "Your items cannot be loaded" : "That didn’t go through"}</strong>
              <p>{listError}</p>
            </div>
          )}
          {reading && (
            <p className={s.labelHint}>
              {stale ? "The list could not refresh: reload the page to see the latest." : "This list updates by itself while WDB reads."}
            </p>
          )}
          {items === null ? (
            !listError && <p className={s.columnEmpty}>Loading…</p>
          ) : items.length === 0 ? (
            <p className={s.columnEmpty}>
              <BrandMark size={28} className={s.emptyMark} />
              Nothing yet. What you add appears here.
            </p>
          ) : (
            <ul className={`${x.rows} ${x.items}`}>
              {items.map((i) => (
                <li key={i.id}>
                  <span className={x.grow}>
                    <Link href={`/items/${i.id}`}>{itemName(i)}</Link>
                  </span>
                  <TypePicker item={i} canEdit={i.can.edit} busy={busy} onSave={(t) => retype(i.id, t)} />
                  <span className={x.tag}>{STATE_LABEL[i.state]}</span>
                  {i.can.retry && (
                    <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                      aria-label={`Try ${itemName(i)} again`} onClick={() => change(() => moveItem(i.id, "retry"))}>
                      Try again
                    </button>
                  )}
                  <span className={x.meta}>{when(i.history[0].at)}</span>
                  {i.can.delete && (
                    <button type="button" className={x.remove} disabled={busy}
                      aria-label={`Delete ${itemName(i)}`} onClick={() => setDeleting(i.id)}>
                      Delete
                    </button>
                  )}
                  {deleting === i.id && (
                    <Confirm className={x.rowConfirm} title={`Delete “${itemName(i)}”?`} action="Delete" busy={busy}
                      onCancel={() => setDeleting(null)}
                      onConfirm={() => change(async () => { await moveItem(i.id, "delete"); setDeleting(null); })}>
                      {DELETING}
                    </Confirm>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
