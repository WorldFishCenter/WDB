"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { BrandMark } from "@/components/BrandMark";
import { Icon } from "@/components/Icon";
import { TypePicker } from "@/components/items/TypePicker";
import { addItem, editItem, itemName, myItems, STATE_LABEL, when, type AddInput, type ItemType, type Row } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

type Choice = AddInput["kind"];
const CHOICES: { kind: Choice; label: string }[] = [
  { kind: "file", label: "File" },
  { kind: "link", label: "Link" },
  { kind: "note", label: "Note" },
  { kind: "idea", label: "Idea" },
];
const ACCEPT = ".pdf,.docx,.md,.markdown,.csv,.xlsx";

/** Add a file, link, note or idea; private unless the person shares it. Their items below. */
export default function AddPage() {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [kind, setKind] = useState<Choice>("file");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [text, setText] = useState("");
  const [share, setShare] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [items, setItems] = useState<Row[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [stale, setStale] = useState(false); // a look again failed while WDB reads an item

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

  async function retype(id: string, type: ItemType) {
    setBusy(true);
    setListError(null);
    try {
      await editItem(id, { type });
      setItems(await myItems());
    } catch (e) {
      setListError((e as Error).message);
    }
    setBusy(false);
  }

  const ready = kind === "file" ? !!file : kind === "link" ? url.trim() !== "" : text.trim() !== "";

  async function add() {
    setBusy(true);
    setError(null);
    try {
      const input: AddInput =
        kind === "file" ? { kind, share, file: file! }
        : kind === "link" ? { kind, share, url: url.trim() }
        : { kind, share, text };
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
                accept={ACCEPT}
                hidden
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
              {file ? (
                <div className={s.chosen}>
                  <Icon name={/\.(csv|xlsx)$/i.test(file.name) ? "data" : "doc"} size={22} />
                  <div>
                    <b>{file.name}</b>
                    <br />
                    <span>{Math.max(1, Math.round(file.size / 1024))} KB</span>
                  </div>
                  <button type="button" className={`${s.btn} ${s.small}`} onClick={() => input.current?.click()}>
                    Choose another
                  </button>
                </div>
              ) : (
                <button
                  type="button"
                  className={s.drop}
                  onClick={() => input.current?.click()}
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    setFile(e.dataTransfer.files?.[0] ?? null);
                  }}
                >
                  <Icon name="upload" size={26} />
                  <span className={s.dropTitle}>Choose a file, or drop it here</span>
                  <span className={s.dropHint}>PDF, Word (.docx), Markdown, or one table (.csv, .xlsx)</span>
                </button>
              )}
            </>
          )}

          {kind === "link" && (
            <>
              <label className={s.label} htmlFor="add-url">
                Link
                <span className={s.labelHint}>A public web page, or a PDF, Word file or table on the web.</span>
              </label>
              <input
                id="add-url"
                className={`${s.field} ${s.fieldSans}`}
                type="url"
                placeholder="https://"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
              />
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
            <input type="checkbox" checked={share} onChange={(e) => setShare(e.target.checked)} />
            <span>
              Share with the organisation
              <span className={s.labelHint}>
                An admin reviews it before everyone can see it. Unshared, only you and the admins can.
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
            <button type="button" className={`${s.btn} ${s.primary}`} onClick={add} disabled={!ready || busy}>
              {busy ? "Adding…" : "Add"}
            </button>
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
                  <span className={x.meta}>{when(i.history[0].at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
