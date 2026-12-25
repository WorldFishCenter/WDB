"use client";

import { useEffect, useState, type FormEvent } from "react";
import { asOf } from "@/lib/answerFormat";
import { cachedQuery, call, onMutation } from "@/lib/coreClient";
import { Icon } from "./Icon";
import { Problem } from "./page/Page";
import { useHeaderStatus } from "./useAppState";
import c from "./claude.module.scss";
import s from "./ingestion/ingest.module.scss";
import x from "./items/items.module.scss";
import q from "./quickstart/quickstart.module.scss";
import { useModalDialog } from "./quickstart/useModalDialog";

const OPEN = "wdb:open-claude-key";
// Anthropic's own pages: where a key is made, and the steps (platform.claude.com/docs/en/get-api-key).
const CONSOLE = "https://platform.claude.com/keys/api-keys";
const HOW = "https://platform.claude.com/docs/en/get-api-key";
const WHY =
  "WDB asks Claude with your own key: to answer what you ask, and to read what you add. Anthropic bills the account the key belongs to.";

/** What the API says of the caller's key: its last four characters and when they added it, never the key. */
interface Shown {
  hint: string | null;
  added: string | null;
}

/** Opens the dialog from anywhere: the account menu, or a notice that a key is needed. */
export function openClaudeKey() {
  window.dispatchEvent(new Event(OPEN));
}

const keyQuery = cachedQuery<Shown>("/claude-key", "account");

/**
 * Where asking or adding starts (Ask, Add, the quickstart) and under a question that did not go through:
 * says a key is needed, with the way to add one. Nothing once they have one, or where WDB runs without Claude.
 */
export function KeyNeeded({ className = "" }: { className?: string }) {
  const { health } = useHeaderStatus();
  const [shown, setShown] = useState<Shown | null>(() => keyQuery.peek() ?? null);
  useEffect(() => {
    const load = () => void keyQuery.fetch().then(setShown, () => {});
    load();
    return onMutation(load, ["account"]);
  }, []);
  if (health?.backend !== "live" || !shown || shown.hint) return null;
  return (
    <div className={`${s.notice} ${className}`}>
      <strong>Add your Claude API key to start</strong>
      <p>{WHY}</p>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} onClick={openClaudeKey}>
          Add your key
        </button>
      </div>
    </div>
  );
}

/** The person's own Claude API key (T58): WDB asks Claude with it, for what they ask and to read what they add. */
export function ClaudeKeyDialog() {
  const [open, setOpen] = useState(false);
  const [shown, setShown] = useState<Shown | null>(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ title: string; text: string } | null>(null);

  useEffect(() => {
    const show = () => {
      setOpen(true);
      setProblem(null);
      call<Shown>("/claude-key", { tag: "account" }).then(setShown, (e: Error) =>
        setProblem({ title: "WDB could not say whether you have a key", text: e.message }),
      );
    };
    window.addEventListener(OPEN, show);
    return () => window.removeEventListener(OPEN, show);
  }, []);

  const close = () => {
    setOpen(false);
    setKey("");
  };
  const dialog = useModalDialog(open, close);

  const run = async (title: string, request: () => Promise<Shown>) => {
    setBusy(true);
    setProblem(null);
    try {
      setShown(await request());
      setKey("");
    } catch (e) {
      setProblem({ title, text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const save = (e: FormEvent) => {
    e.preventDefault();
    run("The key was not saved", () =>
      call<Shown>("/claude-key", { method: "POST", body: { key }, invalidates: ["account"] }),
    );
  };

  const remove = () =>
    run("The key was not removed", async () => {
      await call("/claude-key", { method: "DELETE", invalidates: ["account"] });
      return { hint: null, added: null };
    });

  return (
    <dialog {...dialog} className={q.dialog} aria-labelledby="wdb-key-title" aria-describedby="wdb-key-lead">
      <div className={q.dialogBody}>
        <div className={q.dialogHead}>
          <h2 id="wdb-key-title" className={q.dialogTitle}>
            Your Claude API key
          </h2>
          <button type="button" className={q.closeBtn} onClick={close} aria-label="Close">
            <Icon name="close" size={16} />
          </button>
        </div>

        <p id="wdb-key-lead" className={q.dialogLead}>
          {WHY}
        </p>

        {shown?.hint ? (
          <p className={q.dialogLead}>
            <strong>In use:</strong> your key ending {shown.hint}
            {shown.added ? `, added ${asOf(shown.added.slice(0, 10))}` : ""}.
          </p>
        ) : (
          shown && <p className={q.dialogLead}>You have not added a key yet.</p>
        )}

        <div className={c.stepsPart}>
          <p className={q.signsTitle}>Get a key</p>
          <ol className={c.steps}>
            <li>
              In the Claude Console, open{" "}
              <a href={CONSOLE} target="_blank" rel="noopener noreferrer">
                API keys
              </a>{" "}
              and create a key linked to you, for one workspace.
            </li>
            <li>Make sure that workspace’s organisation has credit.</li>
            <li>Copy the key: the Console shows it only once.</li>
          </ol>
          <p className={c.help}>
            Anthropic’s help has{" "}
            <a href={HOW} target="_blank" rel="noopener noreferrer">
              the current steps
            </a>
            .
          </p>
        </div>

        <form onSubmit={save}>
          <label className={s.label} htmlFor="wdb-key">
            {shown?.hint ? "Replace it with another key" : "Paste your key"}
          </label>
          <input
            id="wdb-key"
            className={`${s.field} ${s.fieldSans}`}
            type="password"
            autoComplete="off"
            spellCheck={false}
            placeholder="sk-ant-…"
            value={key}
            onChange={(e) => setKey(e.target.value)}
          />
          {problem && (
            <div className={c.keyProblem}>
              <Problem title={problem.title}>{problem.text}</Problem>
            </div>
          )}

          <div className={q.privacyStrip}>
            <Icon name="lock" size={15} />
            <p>
              WDB checks the key with Anthropic, keeps it encrypted and never shows it again, here or anywhere.
              Remove it whenever you like.
            </p>
          </div>

          <div className={q.dialogFoot}>
            <div className={q.footLeft}>
              <button type="submit" className={q.primaryBtn} disabled={busy || !key.trim()}>
                {busy ? "Checking…" : "Save key"}
              </button>
            </div>
            {shown?.hint && (
              <button type="button" className={`${s.btn} ${s.danger}`} onClick={remove} disabled={busy}>
                Remove key
              </button>
            )}
          </div>
        </form>
      </div>
    </dialog>
  );
}
