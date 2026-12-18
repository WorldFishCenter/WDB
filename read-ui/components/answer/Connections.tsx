"use client";

import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Association, Claim } from "@/lib/contract";
import { isCitationA } from "@/lib/contract";
import { factOf, fileName, type Fact } from "@/lib/answerFormat";
import { claimNodeIds } from "@/lib/graphData";
import { useExploration } from "@/lib/exploration";
import { SourceLink } from "../SourceLink";
import { GraphView } from "../graph/GraphView";
import { Icon } from "../Icon";
import s from "./answer.module.scss";

const PER_GROUP = 5; // rows per relationship before "Show all"

/**
 * The graph facts behind the answer (Mode A): a reasoned answer as prose, the notes it rests on
 * in the margin, then each listed link as a plain sentence, grouped by relationship when there are several,
 * with the note that states it; inferred links are flagged. The interactive graph of the
 * answer's associations is one toggle away.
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

  const { prose, groups } = useMemo(() => {
    const prose: Claim[] = [];
    const map = new Map<string, { claim: Claim; fact: Fact }[]>();
    for (const claim of claims) {
      const fact = factOf(claim);
      if (!fact.parsed) prose.push(claim);
      else (map.get(fact.relation) ?? map.set(fact.relation, []).get(fact.relation)!).push({ claim, fact });
    }
    return { prose, groups: [...map.entries()].sort((a, b) => b[1].length - a[1].length) };
  }, [claims]);
  const facts = groups.reduce((n, [, items]) => n + items.length, 0);
  const proseSources = useMemo(() => sourcesOf(prose), [prose]);

  // Collapsed, each relationship shows its first rows, so every kind of link stays visible.
  const truncated = groups.some(([, items]) => items.length > PER_GROUP);
  const shown = groups.map(([rel, items]) => [rel, expanded ? items : items.slice(0, PER_GROUP), items.length] as const);

  if (view === "graph") {
    return (
      <div className={s.row}>
        <div className={s.main}>
          <div className={s.graphFrame}>
            <GraphView associations={associations} />
          </div>
        </div>
        <aside className={s.side}>
          <div className={`${s.sideNote} ${s.sideNoteGraph}`}>
            <p>
              {associations.length.toLocaleString("en")} recorded links around the things this answer
              mentions. Click a node to light its links.
            </p>
            <p>Dashed lines are inferred links: leads, not stated facts.</p>
          </div>
        </aside>
      </div>
    );
  }

  return (
    <div className={s.row}>
      <div className={s.main}>
        {prose.map((claim, i) => (
          <div key={i} className={`${s.prose} ${s.reasoned}`}>
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{claim.text}</ReactMarkdown>
          </div>
        ))}
        {shown.map(([rel, items, total]) => (
          <div className={s.factGroup} key={rel}>
            {groups.length > 1 && (
              <p className={s.factGroupName}>
                {rel} · {total}
              </p>
            )}
            <ul className={s.facts}>
              {items.map(({ claim, fact }, i) => (
                <FactRow key={i} claim={claim} fact={fact} />
              ))}
            </ul>
          </div>
        ))}
        {truncated && (
          <button type="button" className={s.secondaryBtn} onClick={() => setExpanded((v) => !v)}>
            {expanded ? "Show fewer" : `Show all ${facts} links`}
          </button>
        )}
      </div>
      <aside className={s.side}>
        <div className={`${s.sideNote} ${s.sideNoteGraph}`}>
          {proseSources.length > 0 && (
            <>
              <p className={s.sideTitle}>Stated in</p>
              <ul className={s.sideSources}>
                {proseSources.map((c) => (
                  <li key={c.item || c.source_file}>
                    <SourceLink cite={c}>{c.title || fileName(c.source_file)}</SourceLink>
                  </li>
                ))}
              </ul>
            </>
          )}
          {facts > 0 && <p>Each link is stated in the note named beside it.</p>}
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

/** The notes a set of graph claims rests on, each once. */
function sourcesOf(claims: Claim[]) {
  const cites = claims.flatMap((c) => c.citations.filter(isCitationA)).filter((c) => c.source_file);
  return [...new Map(cites.map((c) => [c.item || c.source_file, c])).values()];
}

function FactRow({ claim, fact }: { claim: Claim; fact: Fact }) {
  const { highlightNodes, clearHighlight } = useExploration();
  const sources = sourcesOf([claim]);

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
        {sources.map((c) => (
          <SourceLink key={c.item || c.source_file} cite={c} className={s.factSource}>
            <Icon name="doc" size="1em" />
            <span>{c.title || fileName(c.source_file)}</span>
          </SourceLink>
        ))}
      </span>
    </li>
  );
}
