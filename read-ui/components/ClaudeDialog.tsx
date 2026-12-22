"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "./Icon";
import c from "./claude.module.scss";
import q from "./quickstart/quickstart.module.scss";

/** The WDB connector's address, exactly as Claude is given it (wdb-mcp on Cloud Run, RUNNING.md). */
export const CONNECTOR_URL = "https://wdb-mcp-lhktrrddha-ew.a.run.app/mcp";
const SKILL_URL = new URL("/wdb-brain.zip", CONNECTOR_URL).href;
const OPEN = "wdb:open-claude";
// Anthropic keeps these current as Claude's menus change; the steps here name the actions, not the menus.
const HELP = {
  connectors: "https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp",
  skills: "https://support.claude.com/en/articles/12512180-using-skills-in-claude",
};

/** Opens the dialog from anywhere: the Ask page, the mobile menu. */
export function openClaude() {
  window.dispatchEvent(new Event(OPEN));
}

/** How to ask WDB from Claude: connect once, add WDB's rules, keep chats private (WDB_IN_CLAUDE.md). */
export function ClaudeDialog() {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const dialogRef = useRef<HTMLDialogElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener(OPEN, show);
    return () => window.removeEventListener(OPEN, show);
  }, []);

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;
    if (open && !el.open) {
      openerRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      el.showModal();
    } else if (!open && el.open) {
      el.close();
      openerRef.current?.focus();
    }
  }, [open]);

  const close = () => setOpen(false);

  const copy = async () => {
    await navigator.clipboard.writeText(CONNECTOR_URL);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <dialog
      ref={dialogRef}
      className={q.dialog}
      aria-labelledby="wdb-claude-title"
      aria-describedby="wdb-claude-lead"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
      onClick={(e) => {
        if (e.target === dialogRef.current) close();
      }}
    >
      <div className={q.dialogBody}>
        <div className={q.dialogHead}>
          <h2 id="wdb-claude-title" className={q.dialogTitle}>
            Use WDB in Claude
          </h2>
          <button type="button" className={q.closeBtn} onClick={close} aria-label="Close">
            <Icon name="close" size={16} />
          </button>
        </div>

        <p id="wdb-claude-lead" className={q.dialogLead}>
          Ask WDB from Claude, on the web, the desktop app or your phone. Claude looks up what WDB holds and cites
          every fact with a link back here: the same knowledge base, and the same rules on who sees what.
        </p>

        <p className={q.signsTitle}>Set up once</p>
        <ol className={c.steps}>
          <li>
            <strong>Add WDB to Claude.</strong> In Claude’s settings, add a custom connector, name it WDB and paste
            this address. Then connect it and sign in with your WDB email.
            <span className={c.address}>
              <code>{CONNECTOR_URL}</code>
              <button type="button" className={c.copy} onClick={copy}>
                {copied ? "Copied" : "Copy"}
              </button>
            </span>
          </li>
          <li>
            <strong>Keep your chats private.</strong> On a personal plan, turn off the privacy setting that lets
            Anthropic use your chats to improve Claude.
          </li>
          <li>
            <strong>Add WDB’s rules.</strong>{" "}
            <a href={SKILL_URL} download>
              Download the WDB skill
            </a>{" "}
            and upload it in Claude’s settings, where skills are added (paid plans). Skills need Claude’s code
            execution turned on.
          </li>
        </ol>
        <p className={c.help}>
          Claude’s menus change from time to time. Anthropic’s help has the current steps for{" "}
          <a href={HELP.connectors} target="_blank" rel="noopener noreferrer">
            custom connectors
          </a>{" "}
          and{" "}
          <a href={HELP.skills} target="_blank" rel="noopener noreferrer">
            skills
          </a>
          .
        </p>

        <p className={q.signsTitle}>Then ask</p>
        <p className={c.then}>
          In a chat, switch WDB on among its connectors. Ask in plain words, in any language; say “in WDB” when you want
          only what WDB holds.
        </p>

        <div className={q.privacyStrip}>
          <Icon name="lock" size={15} />
          <p>
            <strong>You see what you see here:</strong> the organisation’s items and your own private ones. Claude cannot
            change WDB, and WDB keeps no copy of your chats.
          </p>
        </div>

        <div className={q.dialogFoot}>
          <div className={q.footLeft}>
            <a className={c.openClaude} href="https://claude.ai/new" target="_blank" rel="noopener noreferrer">
              Open Claude <Icon name="external" size={14} />
            </a>
          </div>
        </div>
      </div>
    </dialog>
  );
}
