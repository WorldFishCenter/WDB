"use client";

import { useMemo, useState } from "react";
import type { Association, Claim } from "@/lib/contract";
import { isCitationA } from "@/lib/contract";
import { fileName, parseFact, type Fact } from "@/lib/answerFormat";
import { claimNodeIds } from "@/lib/graphData";
import { useExploration } from "@/lib/exploration";
import { useGraphData } from "@/lib/graphStore";
import { useSourceViewer } from "../source/SourceViewerProvider";
import { GraphView } from "../graph/GraphView";
import { EntityView } from "../EntityView";
import { Icon } from "../Icon";
import s from "./answer.module.scss";

const PER_GROUP = 5; // rows per relationship before "Show all"

/**
 * The graph facts behind the answer (Mode A) as plain sentences, grouped by relationship, each
 * with the note that states it; inferred links are flagged. The interactive graph of the
 * answer's associations is one toggle away, with the clicked entity's record in the margin.
 */
export function Connections({
  claims,
  associations,
  view,
  onView,
}: {
  claims: Claim[];
  associations: Association[];
  view: "list" | "graph";
  onView: (v: "list" | "graph") => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const { focusEntity } = useExploration();
  const { graphError } = useGraphData();

  const groups = useMemo(() => {
    const map = new Map<string, { claim: Claim; fact: Fact }[]>();
    for (const claim of claims) {
      const fact = parseFact(claim);
      const key = fact.relation || "other";
      (map.get(key) ?? map.set(key, []).get(key)!).push({ claim, fact });
    }
    return [...map.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [claims]);

  // Collapsed, each relationship shows its first rows, so every kind of link stays visible.
  const truncated = groups.some(([, items]) => items.length > PER_GROUP);
  const shown = groups.map(([rel, items]) => [rel, expanded ? items : items.slice(0, PER_GROUP), items.length] as const);

  if (view === "graph") {
    return (
      <div className={s.row}>
        <div className={s.main}>
          {graphError && (
            <p className={s.notice} role="status">
              The full knowledge graph could not be loaded ({graphError}). The map below shows only
              this answer&apos;s connections.
            </p>
          )}
          <div className={s.graphFrame}>
            <GraphView associations={associations} />
          </div>
        </div>
        <aside className={s.side}>
          {focusEntity ? (
            <EntityView entityId={focusEntity} />
          ) : (
            <div className={`${s.sideNote} ${s.sideNoteGraph}`}>
              <p>
                {associations.length.toLocaleString("en")} recorded links around the things this answer
                mentions. Click a node to see everything the graph records about it, or expand its
                neighbours.
              </p>
              <p>Dashed lines are inferred links: leads, not stated facts.</p>
            </div>
          )}
        </aside>
      </div>
    );
  }

  return (
    <div className={s.row}>
      <div className={s.main}>
        {shown.map(([rel, items, total]) => (
          <div className={s.factGroup} key={rel}>
            <p className={s.factGroupName}>
              {rel} · {total}
            </p>
            <ul className={s.facts}>
              {items.map(({ claim, fact }, i) => (
                <FactRow key={i} claim={claim} fact={fact} />
              ))}
            </ul>
          </div>
        ))}
        {truncated && (
          <button type="button" className={s.secondaryBtn} onClick={() => setExpanded((v) => !v)}>
            {expanded ? "Show fewer" : `Show all ${claims.length} connections`}
          </button>
        )}
      </div>
      <aside className={s.side}>
        <div className={`${s.sideNote} ${s.sideNoteGraph}`}>
          <p>Relationships recorded in the knowledge graph, each stated in the note named beside it.</p>
          {associations.length > 0 && (
            <p>
              <button type="button" className={s.linkBtn} onClick={() => onView("graph")}>
                See them as a graph
              </button>
            </p>
          )}
        </div>
      </aside>
    </div>
  );
}

function FactRow({ claim, fact }: { claim: Claim; fact: Fact }) {
  const { highlightNodes, clearHighlight } = useExploration();
  const { openSource } = useSourceViewer();
  const sources = [...new Set(claim.citations.filter(isCitationA).map((c) => c.source_file).filter(Boolean))];

  return (
    <li
      className={s.fact}
      onMouseEnter={() => highlightNodes(claimNodeIds(claim))}
      onMouseLeave={() => clearHighlight()}
    >
      <span>
        {fact.parsed ? (
          <>
            <span className={s.factEntity}>{fact.subject}</span>
            <span className={`${s.factRel} ${fact.inferred ? s.factRelInferred : ""}`}>{fact.relation}</span>
            <span className={s.factEntity}>{fact.object}</span>
          </>
        ) : (
          <span className={s.factEntity}>{fact.subject}</span>
        )}
      </span>
      <span className={s.factMeta}>
        {fact.inferred && (
          <span className={s.inferredTag} title="Reasoned by the extractor, not stated in the source. Treat it as a lead.">
            Inferred
          </span>
        )}
        {sources.map((path) => (
          <button
            type="button"
            key={path}
            className={s.factSource}
            onClick={() => openSource(path)}
            title={`Open ${path}`}
          >
            <Icon name="doc" size="1em" />
            <span>{fileName(path)}</span>
          </button>
        ))}
      </span>
    </li>
  );
}
