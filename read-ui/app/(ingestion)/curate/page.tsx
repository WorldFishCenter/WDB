"use client";

import { useState } from "react";
import { IngestionHeader } from "@/components/ingestion/IngestionHeader";
import { OfflineNotice } from "@/components/ingestion/OfflineNotice";
import { Board, type BoardColumn } from "@/components/ingestion/Board";
import { ContributionDrawer } from "@/components/ingestion/ContributionDrawer";
import { cardStatus, formatWord, lastMoved } from "@/components/ingestion/describe";
import { useIngestion } from "@/lib/ingestion/store";
import { STAGE_OF } from "@/lib/ingestion/states";
import s from "@/components/ingestion/ingest.module.scss";

/** The curators' board: everything by stage, with "To review" as their column. */
export default function CuratePage() {
  const { submissions, backendOnline, loading, initiativeName } = useIngestion();
  const [openId, setOpenId] = useState<string | null>(null);

  const by = (stage: string) => submissions.filter((x) => STAGE_OF[x.state] === stage);
  const publishing = by("publishing");
  const columns: BoardColumn[] = [
    {
      key: "yours",
      title: "With contributors",
      hint: "Being checked, or sent back to them.",
      empty: "Nobody is checking a draft right now.",
      items: by("yours"),
    },
    {
      key: "curators",
      title: "To review",
      hint: "Sign each one off, or send it back with a reason.",
      empty: "Nothing to review. New contributions appear here.",
      items: by("curators"),
      mine: true,
    },
    {
      key: "publishing",
      title: "Being published",
      hint: "Signed off. Goes live at the next graph build.",
      empty: "Nothing waiting for the build.",
      items: publishing,
      top: <BuildHandoff waiting={publishing.filter((x) => x.state === "QUEUED").length} />,
    },
    {
      key: "live",
      title: "Live",
      hint: "In the knowledge base.",
      empty: "Nothing published from here yet.",
      items: by("live"),
    },
  ];

  const item = openId ? submissions.find((x) => x.id === openId) : undefined;

  return (
    <>
      <IngestionHeader role="curator" />
      <main className={s.page}>
        <div className={s.pageHead}>
          <div>
            <h1 className={s.title}>Review contributions</h1>
            <p className={s.lead}>
              Read each note, then sign it off or send it back with a reason. Signed-off work goes live
              at the next graph build.
            </p>
          </div>
        </div>

        {!backendOnline && <OfflineNotice />}

        {loading ? (
          <p className={s.columnEmpty}>Loading contributions…</p>
        ) : (
          <Board
            columns={columns}
            openId={item?.id ?? null}
            onOpen={setOpenId}
            status={(sub) => cardStatus(sub, "curator")}
            meta={(sub) => `${formatWord(sub.format)} · ${initiativeName(sub.initiative)} · by ${sub.provenance.contributor} · ${lastMoved(sub)}`}
          />
        )}
      </main>

      {item && <ContributionDrawer key={item.id} sub={item} role="curator" onClose={() => setOpenId(null)} />}
    </>
  );
}

/**
 * The maintainer's step: hand the signed-off queue to the pinned graph build (it cannot run
 * headless; see wdb_ingest/README.md), then publish once it has run.
 */
function BuildHandoff({ waiting }: { waiting: number }) {
  const { build, building, runBuild, confirmBuild, backendOnline } = useIngestion();

  if (building) {
    return (
      <div className={s.handoff} role="status">
        <p>
          <strong>Handed off to the graph build.</strong> {build?.message} The maintainer runs this
          command to build and publish:
        </p>
        {build?.command && <code>{build.command}</code>}
        <button type="button" className={`${s.btn} ${s.primary} ${s.small}`} onClick={confirmBuild}>
          Mark as published
        </button>
      </div>
    );
  }
  if (waiting === 0) return null;
  return (
    <div className={s.handoff}>
      <p>
        {waiting} signed off and waiting. Only the maintainer runs the graph build that publishes them.
      </p>
      <button type="button" className={`${s.btn} ${s.small}`} onClick={runBuild} disabled={!backendOnline}>
        Hand off to the graph build
      </button>
    </div>
  );
}
