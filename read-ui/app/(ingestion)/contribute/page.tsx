"use client";

import { useState } from "react";
import { IngestionHeader } from "@/components/ingestion/IngestionHeader";
import { OfflineNotice } from "@/components/ingestion/OfflineNotice";
import { Board, type BoardColumn } from "@/components/ingestion/Board";
import { ContributionDrawer } from "@/components/ingestion/ContributionDrawer";
import { AddFile } from "@/components/ingestion/AddFile";
import { cardStatus, formatWord, lastMoved } from "@/components/ingestion/describe";
import { Icon } from "@/components/Icon";
import { useIngestion } from "@/lib/ingestion/store";
import { STAGE_OF } from "@/lib/ingestion/states";
import s from "@/components/ingestion/ingest.module.scss";

/** The contributor's board: their files by stage, and one place to add a new one. */
export default function ContributePage() {
  const { submissions, backendOnline, loading, initiativeName } = useIngestion();
  const [open, setOpen] = useState<{ kind: "add" } | { kind: "item"; id: string } | null>(null);

  const by = (stage: string) => submissions.filter((x) => STAGE_OF[x.state] === stage);
  const columns: BoardColumn[] = [
    {
      key: "yours",
      title: "To check",
      hint: "Read the note we drafted, fill its gaps, send it on.",
      empty: "Nothing waiting for you. Add a file to start.",
      items: by("yours"),
      mine: true,
    },
    {
      key: "curators",
      title: "With the curators",
      hint: "Waiting for a curator to sign it off.",
      empty: "Nothing waiting for a curator.",
      items: by("curators"),
    },
    {
      key: "publishing",
      title: "Being published",
      hint: "Signed off. Joins at the next graph build.",
      empty: "Nothing being published.",
      items: by("publishing"),
    },
    {
      key: "live",
      title: "Live",
      hint: "In the knowledge base. Ask can answer from it.",
      empty: "None of your files are live yet.",
      items: by("live"),
    },
  ];

  const item = open?.kind === "item" ? submissions.find((x) => x.id === open.id) : undefined;

  return (
    <>
      <IngestionHeader role="contributor" />
      <main className={s.page}>
        <div className={s.pageHead}>
          <div>
            <h1 className={s.title}>Add to the knowledge base</h1>
            <p className={s.lead}>
              Add a dataset, report or note. We draft a short note that describes it, you check the
              note, a curator signs it off, and then Ask can answer from it.
            </p>
          </div>
          <button
            type="button"
            className={`${s.btn} ${s.primary} ${s.headAction}`}
            onClick={() => setOpen({ kind: "add" })}
            disabled={!backendOnline}
          >
            <Icon name="upload" size="1.1em" />
            Add a file
          </button>
        </div>

        {!backendOnline && <OfflineNotice />}

        {loading ? (
          <p className={s.columnEmpty}>Loading your contributions…</p>
        ) : (
          <Board
            columns={columns}
            openId={item?.id ?? null}
            onOpen={(id) => setOpen({ kind: "item", id })}
            status={(sub) => cardStatus(sub, "contributor")}
            meta={(sub) => `${formatWord(sub.format)} · ${initiativeName(sub.initiative)} · ${lastMoved(sub)}`}
          />
        )}
      </main>

      {open?.kind === "add" && (
        <AddFile onClose={() => setOpen(null)} onAdded={(sub) => setOpen({ kind: "item", id: sub.id })} />
      )}
      {item && <ContributionDrawer key={item.id} sub={item} role="contributor" onClose={() => setOpen(null)} />}
    </>
  );
}
