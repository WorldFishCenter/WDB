"use client";

import { useRef, useState } from "react";
import { useIngestion } from "@/lib/ingestion/store";
import type { Phase1Format, Submission } from "@/lib/ingestion/types";
import { Icon } from "../Icon";
import { Drawer } from "./Drawer";
import s from "./ingest.module.scss";

// Sample files with real bytes, so the live pipeline runs end to end without a file at hand
// (the CSV is a tidy table the enricher can read).
const SAMPLES: { filename: string; content: string }[] = [
  {
    filename: "kenya_yield_2025.csv",
    content:
      "plot_id,harvest_date,yield_kg,variety\n" +
      "P001,2025-02-14,42.5,DK8031\nP002,2025-03-02,38.1,H614\nP003,2025-03-20,51.7,DK8031\n" +
      "P004,2025-04-01,29.4,Pioneer\nP005,2025-04-12,47.0,H614\nP006,2025-05-03,33.8,DK8031\n",
  },
  { filename: "aquaculture_brief.md", content: "# Aquaculture brief\n\nA short brief for the initiative.\n" },
  { filename: "mombasa_market_survey.pdf", content: "%PDF-1.4 placeholder survey bytes\n" },
];

const ACCEPT = ".pdf,.csv,.xlsx,.xls,.md,.txt,.docx";

function formatOf(filename: string): Phase1Format | "later" | null {
  const ext = filename.toLowerCase().match(/\.[^.]+$/)?.[0] ?? "";
  if ([".csv", ".xlsx", ".xls"].includes(ext)) return "tabular";
  if (ext === ".pdf") return "pdf";
  if ([".md", ".txt", ".docx"].includes(ext)) return "doc";
  if ([".mp4", ".mov", ".png", ".jpg", ".jpeg", ".svg"].includes(ext)) return "later";
  return null;
}

function size(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Adding a file: what happens next, the file, where it belongs, who made it. */
export function AddFile({ onClose, onAdded }: { onClose: () => void; onAdded: (sub: Submission) => void }) {
  const { initiatives, initiativeName, backendOnline, submit, error } = useIngestion();
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<{ name: string; format: Phase1Format; size: string; blob: Blob } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [initiative, setInitiative] = useState("");
  const [author, setAuthor] = useState("");
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);

  function choose(name: string, blob: Blob) {
    const format = formatOf(name);
    if (format === "later") {
      setProblem("Videos and images can’t be added yet. For now: PDFs, tables (.csv, .xlsx) and documents (.md, .txt, .docx).");
      setFile(null);
    } else if (!format) {
      setProblem("This type of file can’t be added. Use a PDF, a table (.csv, .xlsx) or a document (.md, .txt, .docx).");
      setFile(null);
    } else {
      setProblem(null);
      setFile({ name, format, size: size(blob.size), blob });
    }
  }

  async function add() {
    if (!file || !initiative) return;
    setBusy(true);
    const sub = await submit(
      { filename: file.name, format: file.format, sizeLabel: file.size, initiative, author: author.trim(), source_url: source.trim() },
      file.blob,
    );
    setBusy(false);
    if (sub) onAdded(sub);
  }

  return (
    <Drawer
      title="Add a file"
      meta="A dataset, report or note for the shared knowledge base"
      onClose={onClose}
      footer={
        <>
          <span className={s.footNote}>
            {!file ? "Choose a file to continue." : !initiative ? "Choose its initiative to continue." : "Next, we draft a note describing it."}
          </span>
          <button type="button" className={s.btn} onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className={`${s.btn} ${s.primary}`}
            onClick={add}
            disabled={!file || !initiative || busy || !backendOnline}
          >
            {busy ? "Adding…" : "Add and draft the note"}
          </button>
        </>
      }
    >
      <ol className={s.steps} aria-label="What happens next">
        <li>
          <b>You add a file</b>and say where it belongs
        </li>
        <li>
          <b>We draft a note</b>describing it, from the file itself
        </li>
        <li>
          <b>You check the note</b>and fill in what we couldn’t
        </li>
        <li>
          <b>A curator signs it off</b>then Ask can answer from it
        </li>
      </ol>

      {error && (
        <div className={`${s.notice} ${s.noticeDanger}`} role="alert">
          <strong>That didn’t go through</strong>
          <p>{error}</p>
        </div>
      )}

      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) choose(f.name, f);
        }}
      />
      {file ? (
        <div className={s.chosen}>
          <Icon name={file.format === "tabular" ? "data" : "doc"} size={22} />
          <div>
            <b>{file.name}</b>
            <br />
            <span>{file.size}</span>
          </div>
          <button type="button" className={`${s.btn} ${s.small}`} onClick={() => input.current?.click()}>
            Choose another
          </button>
        </div>
      ) : (
        <button
          type="button"
          className={`${s.drop} ${over ? s.dropOver : ""}`}
          onClick={() => input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setOver(true);
          }}
          onDragLeave={() => setOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setOver(false);
            const f = e.dataTransfer.files?.[0];
            if (f) choose(f.name, f);
          }}
        >
          <Icon name="upload" size={26} />
          <span className={s.dropTitle}>Choose a file, or drop it here</span>
          <span className={s.dropHint}>PDF, table (.csv, .xlsx) or document (.md, .txt, .docx)</span>
        </button>
      )}
      {problem && (
        <div className={`${s.notice} ${s.noticeGap} ${s.noticeAfter}`} role="status">
          <p>{problem}</p>
        </div>
      )}
      {!file && (
        <p className={s.samples}>
          No file at hand? Try a sample:{" "}
          {SAMPLES.map((x) => (
            <button key={x.filename} type="button" className={s.textBtn} onClick={() => choose(x.filename, new Blob([x.content]))}>
              {x.filename}
            </button>
          ))}
        </p>
      )}

      <div className={s.formGroup}>
        <label className={s.label} htmlFor="add-initiative">
          Which initiative is it part of?
          <span className={s.labelHint}>Files are kept together by initiative. Not sure? Ask the maintainer.</span>
        </label>
        <select id="add-initiative" className={s.select} value={initiative} onChange={(e) => setInitiative(e.target.value)}>
          <option value="" disabled>
            Choose an initiative
          </option>
          {initiatives.map((i) => (
            <option key={i} value={i}>
              {initiativeName(i)}
            </option>
          ))}
        </select>
      </div>

      <div className={s.formGroup}>
        <label className={s.label} htmlFor="add-author">
          Who made it?
          <span className={s.labelHint}>Optional. Leave it empty if you made it yourself.</span>
        </label>
        <input
          id="add-author"
          className={`${s.field} ${s.fieldSans}`}
          value={author}
          placeholder="For example: Peskas field team"
          onChange={(e) => setAuthor(e.target.value)}
        />
      </div>

      <div className={s.formGroup}>
        <label className={s.label} htmlFor="add-source">
          Where does it come from?
          <span className={s.labelHint}>Optional. A link, or where you got it.</span>
        </label>
        <input
          id="add-source"
          className={`${s.field} ${s.fieldSans}`}
          value={source}
          placeholder="https://…"
          onChange={(e) => setSource(e.target.value)}
        />
      </div>
    </Drawer>
  );
}
