"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AnswerView } from "@/components/AnswerView";
import { KeyNeeded } from "@/components/ClaudeKeyDialog";
import { Icon } from "@/components/Icon";
import { ReplyView } from "@/components/consult/ReplyView";
import { conversationCost, costDetail, formatCost, isReply, OPENING, type Conversation, type Draft, type Turn } from "@/lib/conversations";
import { itemPage, when } from "@/lib/items";
import a from "@/components/answer/answer.module.scss";
import s from "@/components/ingestion/ingest.module.scss";
import { NEW, useChat, type Pending } from "@/components/useAppState";
import { Composer } from "./Composer";
import { Intro } from "./Intro";
import { TurnTools } from "./TurnTools";
import c from "./chat.module.scss";

function reveal(el: HTMLElement | null, smooth: boolean) {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el?.scrollIntoView({ block: "start", behavior: smooth && !still ? "smooth" : "auto" });
}

/**
 * One conversation, set as a notebook of entries on the answer sheet: each entry is headed by the
 * person's own words, then WDB's answer or reply with its sources in the margin. `id` null is a new
 * conversation: the start page until its first message is sent.
 */
export function Thread({ id }: { id: string | null }) {
  const chat = useChat();
  const raw: Pending | undefined = chat.pending[id ?? NEW];
  const created = id ? undefined : raw?.done; // a new conversation just answered, before the address follows
  const pending = created ? undefined : raw;
  const cid = id ?? created ?? null;
  const conv = cid ? chat.cache[cid] : undefined;
  const [failed, setFailed] = useState<string | null>(null);
  const [about, setAbout] = useState<Draft | null>(null);
  const [aboutError, setAboutError] = useState<string | null>(null);
  const [dropped, setDropped] = useState<{ file: File; at: number } | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [renaming, setRenaming] = useState<string | null>(null);
  const [barError, setBarError] = useState<string | null>(null);
  const last = useRef<HTMLElement>(null);
  const waiting = useRef<HTMLElement>(null);
  const opened = useRef(false);
  const { load, send } = chat;
  const known = !!conv;

  useEffect(() => {
    if (id && !known) load(id).catch((e: Error) => setFailed(e.message));
  }, [id, known, load]);

  // Deep links on a new conversation: ?q= asks a question, ?about= brings an idea from its page.
  useEffect(() => {
    if (id) return;
    const params = new URLSearchParams(window.location.search);
    const q = params.get("q")?.trim();
    const item = params.get("about");
    if (!q && !item) return;
    window.history.replaceState(null, "", "/");
    if (q) send(null, { message: q, draft: null });
    else if (item)
      itemPage(item).then(
        (r) => setAbout({ kind: "item", id: item, title: r.item.title || "Untitled" }),
        (e: Error) => setAboutError(e.message),
      );
  }, [id, send]);

  // A conversation opens at its latest entry; a message just sent comes into view at its heading.
  useEffect(() => {
    if (known && !opened.current) {
      opened.current = true;
      reveal(last.current, false);
    }
  }, [known]);
  const asking = !!pending && !pending.error;
  // The answer that takes the waiting entry's place fades in; entries there on opening do not.
  const [wasAsking, setWasAsking] = useState(asking);
  const [fresh, setFresh] = useState(-1);
  if (asking !== wasAsking) {
    setWasAsking(asking);
    if (!asking) setFresh((conv?.turns.length ?? 0) - 1);
  }
  useEffect(() => {
    if (asking) reveal(waiting.current, true);
  }, [asking]);

  const drawerButton = (alwaysLabel = false) => (
    <button
      type="button"
      className={`${c.drawerBtn} ${alwaysLabel ? c.drawerBtnLabeled : ""}`}
      onClick={() => chat.setDrawer(!chat.drawer)}
      aria-label={chat.drawer ? "Close conversations" : "Your conversations"}
      aria-expanded={chat.drawer}
    >
      <Icon name="sidebar" size={16} />
      <span>Conversations</span>
    </button>
  );

  if (!cid && !pending) {
    return (
      <div className={c.thread}>
        <div className={`${c.bar} ${c.barDrawerOnly}`}>
          {drawerButton(true)}
        </div>
        <Intro
          onSend={(m) => send(null, m)}
          about={about}
          aboutError={aboutError}
          restore={chat.restored[NEW] ?? null}
        />
      </div>
    );
  }
  if (id && !conv) {
    return (
      <div className={c.thread}>
        <div className={`${c.bar} ${c.barDrawerOnly}`}>
          {drawerButton(true)}
        </div>
        <div className={c.sheet}>
          {failed ? (
            <div className={c.gone} role="alert">
              <h1 className={c.goneTitle}>This conversation could not be opened</h1>
              <p>{failed}</p>
              <p>A conversation is only ever shown to the person who started it.</p>
              <Link href="/" className={c.primary}>
                New conversation
              </Link>
            </div>
          ) : (
            <p className={c.loading}>Loading…</p>
          )}
        </div>
      </div>
    );
  }

  const turns = conv?.turns ?? [];
  const totalCost = conversationCost(turns);
  const title = conv?.title || pending?.input.message.split("\n")[0] || "New conversation";

  return (
    <div
      className={c.thread}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        const f = e.dataTransfer.files?.[0];
        if (!f) return;
        e.preventDefault();
        setDropped({ file: f, at: Date.now() });
      }}
    >
      <div className={c.bar}>
        {drawerButton(false)}
        {conv && renaming !== null ? (
          <form
            className={c.barRename}
            onSubmit={(e) => {
              e.preventDefault();
              chat.edit(conv.id, { title: renaming.trim() }).then(
                () => setRenaming(null),
                (err: Error) => setBarError(`Not renamed: ${err.message}`),
              );
            }}
          >
            <input
              aria-label="Name of the conversation"
              className={`${s.field} ${s.fieldSans}`}
              value={renaming}
              maxLength={120}
              autoFocus
              onChange={(e) => setRenaming(e.target.value)}
              onKeyDown={(e) => e.key === "Escape" && setRenaming(null)}
            />
            <button type="submit" className={c.textBtn} disabled={!renaming.trim()}>
              Save
            </button>
            <button type="button" className={c.textBtn} onClick={() => setRenaming(null)}>
              Cancel
            </button>
          </form>
        ) : (
          <>
            <h1 className={c.barTitle}>{title}</h1>
            <span className={c.barMeta}>
              {conv && <>Started {when(conv.created)} · </>}
              <Icon name="lock" size={12} /> only you can see it
              {totalCost && (
                <>
                  {" "}·{" "}
                  <span className={c.cost} title={`Conversation total: ${costDetail(totalCost)}`}>
                    {formatCost(totalCost.usd)}
                  </span>
                </>
              )}
            </span>
          </>
        )}
        {conv && renaming === null && (
          <span className={c.barActions}>
            {confirm ? (
              <>
                <button
                  type="button"
                  className={c.danger}
                  onClick={() => chat.remove(conv.id).catch((e: Error) => (setBarError(`Not deleted: ${e.message}`), setConfirm(false)))}
                >
                  Delete for good
                </button>
                <button type="button" className={c.textBtn} onClick={() => setConfirm(false)}>
                  Keep it
                </button>
              </>
            ) : (
              <>
                {barError && (
                  <span className={c.barError} role="alert">
                    {barError}
                  </span>
                )}
                <button type="button" className={c.textBtn} onClick={() => (setRenaming(conv.title), setBarError(null))}>
                  Rename
                </button>
                <button
                  type="button"
                  className={c.textBtn}
                  onClick={() => (setBarError(null), chat.edit(conv.id, { pinned: !conv.pinned }).catch(
                    (e: Error) => setBarError(`Not ${conv.pinned ? "unpinned" : "pinned"}: ${e.message}`)))}
                >
                  {conv.pinned ? "Unpin" : "Pin"}
                </button>
                <button type="button" className={c.textBtn} onClick={() => (setConfirm(true), setBarError(null))}>
                  Delete
                </button>
              </>
            )}
          </span>
        )}
      </div>

      <div className={c.sheet}>
        {conv?.document && <DraftStrip conv={conv} />}
        {turns.map((t, i) => (
          <Entry
            key={i}
            ref={i === turns.length - 1 ? last : undefined}
            turn={t}
            scope={`t${i}`}
            first={i === 0}
            fresh={i === fresh}
            tools={conv && (
              <TurnTools id={conv.id} n={i} turn={t} heading={heading(t.message, t.brought)}
                onTurn={(next) => chat.setTurn(conv.id, i, next)} />
            )}
          />
        ))}
        {pending && (
          <Waiting
            ref={waiting}
            pending={pending}
            first={turns.length === 0}
            followUp={turns.length > 0}
            onStop={() => chat.stop(cid)}
          />
        )}
      </div>

      <div className={c.dock}>
        <Composer
          onSend={(m) => send(cid, m)}
          onStop={() => chat.stop(cid)}
          busy={asking}
          canAttach={!conv?.document && !(asking && pending.input.draft)}
          restore={pending?.error ? pending.input : chat.restored[id ?? NEW] ?? null}
          dropped={dropped}
        />
      </div>
      <p className="wf-sr-only" role="status">
        {chat.announce}
      </p>
    </div>
  );
}

/** The person's own draft: kept with the conversation and nowhere else, and never cited. */
function DraftStrip({ conv }: { conv: Conversation }) {
  const [open, setOpen] = useState(false);
  const idea = !!conv.item;
  return (
    <div className={a.row}>
      <section className={`${a.main} ${c.draft}`} aria-label={idea ? "Your idea" : "Your draft"}>
        <div className={c.draftHead}>
          <Icon name={idea ? "note" : "doc"} size={20} />
          <div className={c.draftText}>
            <p>
              <b>{idea ? "Your idea" : "Your draft"}</b> · {conv.document_name || "Pasted text"} ·{" "}
              {conv.document.length.toLocaleString("en")} characters
            </p>
            <p className={c.draftNote}>
              Only in this conversation: never added to the knowledge base, never cited. What WDB says about it is
              advice.{" "}
              {idea ? <Link href={`/items/${conv.item}`}>Open the idea</Link> : <Link href="/add">Add it to the knowledge base</Link>}
            </p>
          </div>
          <button type="button" className={c.textBtn} aria-expanded={open} onClick={() => setOpen(!open)}>
            {open ? "Hide" : "Show"}
          </button>
        </div>
        {open && <div className={c.draftBody}>{conv.document}</div>}
      </section>
    </div>
  );
}

/** A draft brought without a message is headed by what WDB does with it, not by words the person never wrote. */
function heading(message: string, brought: string | null): string {
  return brought && (!message || message === OPENING) ? "What the knowledge base holds on your draft" : message;
}

function time(iso: string): string {
  const d = new Date(iso);
  return d.toDateString() === new Date().toDateString()
    ? d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
    : when(iso);
}

/** An entry's heading: the person's own words, in the reading voice. */
function Head({ id, message, at, brought }: { id: string; message: string; at: string | null; brought: string | null }) {
  const [all, setAll] = useState(false);
  const long = message.length > 140;
  const folds = message.length > 600;
  return (
    <header className={a.row}>
      <div className={a.main}>
        <p className={c.who}>
          You · {at ? <time dateTime={at}>{time(at)}</time> : "just now"}
          {brought && (
            <>
              {" "}
              · brought <b>{brought}</b>
            </>
          )}
        </p>
        <h2 id={id} className={`${long ? c.askLong : c.ask} ${folds && !all ? c.folded : ""}`}>
          {message}
        </h2>
        {folds && (
          <button type="button" className={c.textBtn} onClick={() => setAll(!all)}>
            {all ? "Show less" : "Show all"}
          </button>
        )}
      </div>
    </header>
  );
}

function Entry({
  turn,
  scope,
  first,
  fresh,
  tools,
  ref,
}: {
  turn: Turn;
  scope: string;
  first: boolean;
  fresh: boolean;
  tools?: React.ReactNode;
  ref?: React.Ref<HTMLElement>;
}) {
  return (
    <article
      ref={ref}
      className={`${first ? c.entryFirst : c.entry} ${fresh ? c.fresh : ""}`}
      aria-labelledby={`${scope}-ask`}
    >
      <Head id={`${scope}-ask`} message={heading(turn.message, turn.brought)} at={turn.at} brought={turn.brought} />
      {isReply(turn) ? (
        <ReplyView turn={turn} scope={scope} />
      ) : (
        turn.asked[0] && <AnswerView answer={turn.asked[0]} scope={`${scope}-`} inThread />
      )}
      {tools && (
        <div className={a.row}>
          <div className={a.main}>{tools}</div>
        </div>
      )}
    </article>
  );
}

function Waiting({
  pending,
  first,
  followUp,
  onStop,
  ref,
}: {
  pending: Pending;
  first: boolean;
  followUp: boolean;
  onStop: () => void;
  ref: React.Ref<HTMLElement>;
}) {
  const d = pending.input.draft;
  const brought = !d ? null : d.kind === "file" ? d.file.name : d.kind === "item" ? d.title : "pasted text";
  return (
    <article ref={ref} className={first ? c.entryFirst : c.entry} aria-busy={!pending.error} aria-labelledby="waiting-ask">
      <Head id="waiting-ask" message={heading(pending.input.message, brought)} at={null} brought={brought} />
      <div className={a.row}>
        <div className={a.main}>
          {pending.error ? (
            <>
              <div className={c.failed} role="alert">
                <h3>That didn’t go through</h3>
                <p>{pending.error}</p>
                <p>Your message is back in the box below: send it again when you are ready.</p>
              </div>
              {/* In the thread, not the docked box: on a phone the dock would cover the reason. */}
              <KeyNeeded />
            </>
          ) : (
            <>
              <p className={a.coverage}>
                {d
                  ? "Reading your draft and looking for what the knowledge base holds on it."
                  : followUp
                    ? "Asking the knowledge base."
                    : "Searching documents, datasets and the knowledge graph."}{" "}
                This can take a minute or two.{" "}
                <button type="button" className={c.stopInline} onClick={onStop}>
                  Stop
                </button>
              </p>
              <div className={c.progress} aria-hidden />
              <div className={c.skeleton} aria-hidden>
                {[92, 100, 84, 96, 60].map((w, i) => (
                  <span key={i} style={{ width: `${w}%` }} />
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </article>
  );
}
