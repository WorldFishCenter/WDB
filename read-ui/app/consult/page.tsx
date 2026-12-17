"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Header } from "@/components/Header";
import { Icon } from "@/components/Icon";
import { listConsults, MAX_DOCUMENT, startConsult, type ConversationSummary } from "@/lib/consult";
import { when } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

const ACCEPT = ".pdf,.docx,.md,.markdown,.txt";

/** Start a consultation on your own text or file; your conversations below. */
export default function ConsultPage() {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const [kind, setKind] = useState<"text" | "file">("text");
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mine, setMine] = useState<ConversationSummary[] | null>(null);

  useEffect(() => {
    listConsults().then(setMine, (e: Error) => setError(e.message));
  }, []);

  const tooLong = kind === "text" && text.length > MAX_DOCUMENT;
  const ready = (kind === "text" ? text.trim() !== "" : !!file) && !tooLong;

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const t = title.trim() || undefined;
      const c = await startConsult(kind === "text" ? { title: t, text } : { title: t, file: file! });
      router.push(`/consult/${c.id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <>
      <Header />
      <main className={`${s.page} ${x.narrow}`}>
        <h1 className={s.title}>Consult the knowledge base</h1>
        <p className={s.lead}>
          Bring a draft proposal, an idea or a paper and talk it through. WDB tells you what the knowledge
          base already holds on it, who worked on it and what is missing, citing every fact. It can draft
          text for you with checkable references.
        </p>

        <div className={s.formGroup}>
          <div className={x.choice} role="group" aria-label="What are you bringing?">
            <button type="button" aria-pressed={kind === "text"} onClick={() => setKind("text")}>
              Text
            </button>
            <button type="button" aria-pressed={kind === "file"} onClick={() => setKind("file")}>
              File
            </button>
          </div>

          {kind === "text" ? (
            <>
              <label className={s.label} htmlFor="consult-text">
                Your text
                <span className={s.labelHint}>Paste the draft, idea or section you want to talk about.</span>
              </label>
              <textarea
                id="consult-text"
                className={s.field}
                rows={12}
                value={text}
                onChange={(e) => setText(e.target.value)}
                aria-invalid={tooLong}
              />
              {tooLong && (
                <p className={s.labelHint} role="alert">
                  Longer than {MAX_DOCUMENT.toLocaleString()} characters: bring the part you want to talk about.
                </p>
              )}
            </>
          ) : (
            <>
              <input ref={input} type="file" accept={ACCEPT} hidden onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              {file ? (
                <div className={s.chosen}>
                  <Icon name="doc" size={22} />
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
                  <span className={s.dropHint}>PDF, Word (.docx), Markdown or text. Read here, not added.</span>
                </button>
              )}
            </>
          )}

          <label className={s.label} htmlFor="consult-title">
            Title <span className={s.labelHint}>Optional. Helps you find the conversation again.</span>
          </label>
          <input
            id="consult-title"
            className={`${s.field} ${s.fieldSans}`}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />

          <p className={s.labelHint}>
            Only you can see this conversation: not other people, not WDB’s admins. Your text is not added to
            the knowledge base, and the conversation is kept until you delete it.
          </p>

          {error && (
            <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
              <strong>That didn’t go through</strong>
              <p>{error}</p>
            </div>
          )}

          <div className={x.actions}>
            <button type="button" className={`${s.btn} ${s.primary}`} onClick={start} disabled={!ready || busy}>
              {busy ? "Reading it…" : "Start"}
            </button>
            {busy && (
              <span className={x.meta} role="status">
                WDB is looking through the knowledge base. This can take a minute or two.
              </span>
            )}
          </div>
        </div>

        <section className={x.section} aria-labelledby="yours">
          <h2 id="yours">Your conversations</h2>
          {mine === null ? (
            <p className={s.columnEmpty}>Loading…</p>
          ) : mine.length === 0 ? (
            <p className={s.columnEmpty}>None yet.</p>
          ) : (
            <ul className={x.rows}>
              {mine.map((m) => (
                <li key={m.id}>
                  <span className={x.grow}>
                    <Link href={`/consult/${m.id}`}>{m.title || "Untitled"}</Link>
                  </span>
                  <span className={x.meta}>
                    {m.turns} {m.turns === 1 ? "reply" : "replies"}
                  </span>
                  <span className={x.meta}>{when(m.created)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
