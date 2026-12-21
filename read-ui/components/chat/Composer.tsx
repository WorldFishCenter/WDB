"use client";

import { useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { ACCEPT, draftProblem, type Draft, type Message } from "@/lib/conversations";
import c from "./chat.module.scss";

// ponytail: a fixed length; a paste longer than this is taken for a draft, with an undo beside it.
const PASTE_AS_DRAFT = 2000;

/**
 * Where the person writes. A message is sent with Enter (Shift+Enter adds a line). A draft comes
 * attached, dropped, pasted (any paste longer than PASTE_AS_DRAFT) or from an idea's page; a
 * conversation holds one. `restore` gives back a message that did not go through.
 */
export function Composer({
  onSend,
  onStop,
  busy,
  large = false,
  canAttach,
  restore,
  initialDraft,
  dropped,
}: {
  onSend: (m: Message) => void;
  onStop?: () => void;
  busy: boolean;
  large?: boolean;
  canAttach: boolean;
  restore?: Message | null;
  initialDraft?: Draft | null;
  dropped?: { file: File; at: number } | null;
}) {
  const input = useRef<HTMLInputElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const [text, setText] = useState(restore?.message ?? "");
  const [draft, setDraft] = useState<Draft | null>(restore?.draft ?? initialDraft ?? null);

  // A message given back, an idea brought in or a file dropped on the thread fills the composer
  // when it arrives (react.dev: adjusting state when a prop changes).
  const [seen, setSeen] = useState({ restore, initialDraft, dropped });
  if (seen.restore !== restore || seen.initialDraft !== initialDraft || seen.dropped !== dropped) {
    setSeen({ restore, initialDraft, dropped });
    if (restore && restore !== seen.restore) {
      setText(restore.message);
      setDraft(restore.draft);
    }
    if (initialDraft && initialDraft !== seen.initialDraft) setDraft(initialDraft);
    if (dropped && dropped !== seen.dropped && canAttach) setDraft({ kind: "file", file: dropped.file });
  }

  const problem = draftProblem(draft);
  const ready = !busy && !problem && (text.trim() !== "" || draft !== null);

  function send() {
    if (!ready) return;
    onSend({ message: text.trim(), draft });
    setText("");
    setDraft(null);
  }

  const placeholder =
    draft?.kind === "item"
      ? "Ask something about it, or press Send to see what the knowledge base holds on it"
      : draft
        ? "Ask something about your draft, or press Send to see what the knowledge base holds on it"
        : large
          ? "Ask about a project, dataset, place or method, or bring a draft"
          : "Ask a follow-up, or ask WDB to draft text for you";

  return (
    <div className={large ? c.composerLarge : c.composer}>
      <form
        className={c.form}
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
        onDragOver={(e) => canAttach && e.preventDefault()}
        onDrop={(e) => {
          const f = e.dataTransfer.files?.[0];
          if (!canAttach || !f) return;
          e.preventDefault();
          e.stopPropagation();
          setDraft({ kind: "file", file: f });
        }}
      >
        {draft && (
          <div className={c.chip}>
            <Icon name={draft.kind === "item" ? "note" : "doc"} size={18} />
            <span className={c.chipText}>
              <b>{draft.kind === "file" ? draft.file.name : draft.kind === "item" ? `Your idea: ${draft.title}` : "Pasted text"}</b>
              <span>
                {draft.kind === "file"
                  ? `${Math.max(1, Math.round(draft.file.size / 1024)).toLocaleString("en")} KB`
                  : draft.kind === "text"
                    ? `${draft.text.length.toLocaleString("en")} characters`
                    : "stays as private as it is"}
              </span>
            </span>
            {draft.kind === "text" && (
              <button
                type="button"
                className={c.chipAction}
                onClick={() => {
                  setText((t) => (t ? `${t}\n\n${draft.text}` : draft.text));
                  setDraft(null);
                  field.current?.focus();
                }}
              >
                Put it in the message instead
              </button>
            )}
            <button type="button" className={c.chipRemove} onClick={() => setDraft(null)} aria-label="Remove the draft">
              <Icon name="close" size={14} />
            </button>
          </div>
        )}
        {problem && (
          <p className={c.chipProblem} role="alert">
            {problem}
          </p>
        )}

        <label htmlFor={large ? "message-large" : "message"} className="wf-sr-only">
          Your message
        </label>
        <textarea
          ref={field}
          id={large ? "message-large" : "message"}
          className={c.field}
          value={text}
          rows={large ? 2 : 1}
          placeholder={placeholder}
          autoFocus={large}
          onChange={(e) => setText(e.target.value)}
          onPaste={(e) => {
            const pasted = e.clipboardData.getData("text");
            if (canAttach && !draft && pasted.length > PASTE_AS_DRAFT) {
              e.preventDefault();
              setDraft({ kind: "text", text: pasted });
            }
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              send();
            }
          }}
        />

        <div className={c.tools}>
          {canAttach && (
            <>
              <input
                ref={input}
                type="file"
                accept={ACCEPT}
                hidden
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) setDraft({ kind: "file", file: f });
                  e.target.value = "";
                }}
              />
              <button type="button" className={c.attach} onClick={() => input.current?.click()}>
                <Icon name="attach" size={16} />
                {draft ? "Choose another draft" : "Attach a draft"}
              </button>
            </>
          )}
          {busy && onStop ? (
            <button type="button" className={c.stop} onClick={onStop} aria-label="Stop answering">
              <Icon name="stop" size={14} />
              Stop
            </button>
          ) : (
            <button type="submit" className={c.send} disabled={!ready}>
              {busy ? "Answering…" : "Send"}
            </button>
          )}
        </div>
      </form>
      <p className={c.privacy}>
        {!canAttach && "This conversation has a draft: start a new one for another. "}
        WDB answers only from WorldFish’s knowledge base. A draft you bring is never added to it or cited.
      </p>
    </div>
  );
}
