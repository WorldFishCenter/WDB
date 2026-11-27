"use client";

import { useMemo } from "react";
import { useExploration } from "@/lib/exploration";
import { communityName, prettifyId } from "@/lib/graphData";
import { useGraphData } from "@/lib/graphStore";
import { humaniseRelation } from "@/lib/answerFormat";
import styles from "./entity.module.scss";

interface Rel {
  other: string;
  outgoing: boolean;
  inferred: boolean;
}

/**
 * What the knowledge graph records about the clicked entity: its relationships grouped by kind,
 * each one a link to follow. It reads the graph; it never generates prose.
 */
export function EntityView({ entityId }: { entityId: string }) {
  const { graph, nodeMeta } = useGraphData();
  const { clearReframe, reframeTo, highlightNodes, clearHighlight } = useExploration();
  const meta = nodeMeta.get(entityId);
  const label = meta?.label || prettifyId(entityId);
  const labelFor = (id: string) => nodeMeta.get(id)?.label || prettifyId(id);

  const groups = useMemo(() => {
    if (!graph) return null;
    const map = new Map<string, Rel[]>();
    graph.links.forEach((l) => {
      if (l.source !== entityId && l.target !== entityId) return;
      const key = humaniseRelation(l.relation || "related to");
      (map.get(key) ?? map.set(key, []).get(key)!).push({
        other: l.source === entityId ? l.target : l.source,
        outgoing: l.source === entityId,
        inferred: l.confidence === "INFERRED",
      });
    });
    return [...map.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [graph, entityId]);

  const total = groups?.reduce((n, [, r]) => n + r.length, 0) ?? 0;

  return (
    <section className={styles.entity} aria-labelledby="entity-name">
      <div className={styles.head}>
        <h3 id="entity-name" className={styles.name}>
          {label}
        </h3>
        <button type="button" className={styles.close} onClick={() => clearReframe()}>
          Close
        </button>
      </div>
      <p className={styles.meta}>
        {meta?.file_type || "concept"} · {communityName(meta?.community ?? 9)}
        {graph && ` · ${total} ${total === 1 ? "relationship" : "relationships"}`}
      </p>

      {!graph ? (
        <p className={styles.empty}>Loading the graph…</p>
      ) : total === 0 ? (
        <p className={styles.empty}>The graph records no relationships for this entity.</p>
      ) : (
        groups!.map(([relation, rels]) => (
          <div className={styles.group} key={relation}>
            <p className={styles.relName}>
              {relation} · {rels.length}
            </p>
            {rels.map((r, i) => (
              <button
                key={`${r.other}-${i}`}
                type="button"
                className={`${styles.rel} ${r.inferred ? styles.relInferred : ""}`}
                onClick={() => reframeTo(r.other)}
                onMouseEnter={() => highlightNodes([r.other])}
                onMouseLeave={() => clearHighlight()}
                title={`${r.outgoing ? `${label} ${relation} ${labelFor(r.other)}` : `${labelFor(r.other)} ${relation} ${label}`}${r.inferred ? " (inferred)" : ""}`}
              >
                <span className={styles.dir} aria-label={r.outgoing ? "outgoing" : "incoming"}>
                  {r.outgoing ? "→" : "←"}
                </span>
                <span className={styles.relTarget}>{labelFor(r.other)}</span>
                {r.inferred && <span className={styles.inferred}>Inferred</span>}
              </button>
            ))}
          </div>
        ))
      )}
    </section>
  );
}
