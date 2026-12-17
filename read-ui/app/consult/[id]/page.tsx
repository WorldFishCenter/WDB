"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { use, useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { ReplyView } from "@/components/consult/ReplyView";
import { deleteConsult, getConsult, sendMessage, type Conversation } from "@/lib/consult";
import { when } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";
import c from "@/components/consult/consult.module.scss";

/** One consultation: the person's document, the turns, and the next message. Only its owner sees it. */
export default function ConversationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [conv, setConv] = useState<Conversation | null>(null);
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    getConsult(id).then(setConv, (e: Error) => setError(e.message));
  }, [id]);

  async function send() {
    const text = message.trim();
    if (!text || !conv) return;
    setPending(text);
    setMessage("");
    setError(null);
    try {
      const turn = await sendMessage(id, text);
      setConv({ ...conv, turns: [...conv.turns, turn] });
    } catch (e) {
      setMessage(text);
      setError((e as Error).message);
    }
    setPending(null);
  }

  async function remove() {
    try {
      await deleteConsult(id);
      router.push("/consult");
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (!conv) {
    return (
      <>
        <Header />
        <main className={c.page}>
          {error ? (
            <div className={`${s.notice} ${s.noticeDanger}`} role="alert">
              <strong>This conversation could not be opened</strong>
              <p>{error}</p>
            </div>
          ) : (
            <p className={s.columnEmpty}>Loading…</p>
          )}
        </main>
      </>
    );
  }

  return (
    <>
      <Header />
      <main className={c.page}>
        <p className={x.meta}>
          <Link href="/consult">Consult</Link> · started {when(conv.created)} · only you can see it
        </p>
        <h1 className={s.title}>{conv.title || "Untitled"}</h1>
        <ul className={c.key} aria-label="How to read the replies">
          <li>
            <span className={c.keyKb}>Serif text with a numbered source</span>: from the knowledge base
          </li>
          <li>
            <span className={c.advice}>Grey text</span>: WDB’s advice, not from the knowledge base
          </li>
        </ul>

        <details className={s.formGroup}>
          <summary className={x.meta}>Your document{conv.item && " (from your idea)"}</summary>
          <div className={c.document}>{conv.document}</div>
        </details>

        {conv.turns.map((t, i) => (
          <section key={i} className={c.turn} aria-label={i === 0 ? "What the knowledge base holds" : `Reply ${i}`}>
            <p className={c.message}>
              {i === 0 ? (
                <b>WDB read your document and looked at what the knowledge base already holds on it.</b>
              ) : (
                <>
                  <b>You</b>
                  {t.message}
                </>
              )}
            </p>
            <ReplyView turn={t} scope={`t${i}`} />
          </section>
        ))}

        {pending && (
          <section className={c.turn} aria-busy>
            <p className={c.message}>
              <b>You</b>
              {pending}
            </p>
            <p className={x.meta} role="status">
              WDB is asking the knowledge base. This can take a minute or two.
            </p>
          </section>
        )}

        <div className={c.compose}>
          <label className={s.label} htmlFor="consult-message">
            Your message
            <span className={s.labelHint}>
              Ask a question, ask for advice, or ask WDB to draft text, such as a “previous work” paragraph.
            </span>
          </label>
          <textarea
            id="consult-message"
            className={s.field}
            rows={4}
            value={message}
            disabled={!!pending}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send();
            }}
          />
          {error && (
            <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
              <strong>That didn’t go through</strong>
              <p>{error}</p>
            </div>
          )}
          <div className={x.actions}>
            <button type="button" className={`${s.btn} ${s.primary}`} onClick={send} disabled={!message.trim() || !!pending}>
              Send
            </button>
            {confirmDelete ? (
              <>
                <button type="button" className={`${s.btn} ${s.danger}`} onClick={remove}>
                  Delete for good
                </button>
                <button type="button" className={s.textBtn} onClick={() => setConfirmDelete(false)}>
                  Keep it
                </button>
              </>
            ) : (
              <button type="button" className={s.textBtn} onClick={() => setConfirmDelete(true)}>
                Delete this conversation
              </button>
            )}
          </div>
        </div>
      </main>
    </>
  );
}
