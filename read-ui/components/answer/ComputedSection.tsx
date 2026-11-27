"use client";

import type { Claim, Figure, Row } from "@/lib/contract";
import { isCitationC } from "@/lib/contract";
import { fileName, groupDigits, headlineNumber, splitComputed, splitNumbers } from "@/lib/answerFormat";
import { useSourceViewer } from "../source/SourceViewerProvider";
import { Icon } from "../Icon";
import s from "./answer.module.scss";

/**
 * Figures computed from data (Mode C): the statement as the API wrote it, its standalone numbers
 * set as figures, the assumptions and confidence it reported, and — on request — the exact query
 * and the rows it returned. The dataset behind it sits in the margin.
 */
export function ComputedSection({ claims, figures }: { claims: Claim[]; figures: Figure[] }) {
  return (
    <>
      {claims.map((claim, i) => (
        <ComputedClaim key={i} claim={claim} />
      ))}
      {figures.map((figure, i) => (
        <div className={s.row} key={`f${i}`}>
          <div className={s.main}>
            <BarChart figure={figure} index={i + 1} />
          </div>
        </div>
      ))}
    </>
  );
}

function ComputedClaim({ claim }: { claim: Claim }) {
  const { openSource } = useSourceViewer();
  const { statement, assumptions, confidence } = splitComputed(claim.text);
  const headline = headlineNumber(statement);
  const cites = claim.citations.filter(isCitationC);

  return (
    <div className={`${s.row} ${s.computed}`}>
      <div className={s.main}>
        <figure className={s.figureBlock}>
          {headline && <p className={s.headline}>{groupDigits(headline)}</p>}
          <figcaption className={headline ? s.caption : s.statement}>
            <Statement text={statement} />
          </figcaption>
        </figure>

        <details className={s.reveal}>
          <summary>How this was computed</summary>
          <div className={s.revealBody}>
            {assumptions.length > 0 && (
              <div className={s.assumptions}>
                <span className={s.smallHead}>Assumptions made</span>
                <ul>
                  {assumptions.map((a) => (
                    <li key={a}>{a}</li>
                  ))}
                </ul>
              </div>
            )}
            {confidence && <p className={s.metaLine}>Confidence reported for this query: {confidence}</p>}
            {cites.map((c, i) => (
              <div key={i} className={s.revealBody}>
                <span className={s.smallHead}>The query</span>
                <pre className={s.sql}>{c.sql}</pre>
                <span className={s.smallHead}>The rows it returned</span>
                <RowsTable rows={c.result} />
              </div>
            ))}
          </div>
        </details>
      </div>

      <aside className={s.side}>
        {cites.map((c, i) => (
          <div className={`${s.sideNote} ${s.sideNoteData}`} key={i}>
            <p className={s.smallHead}>Computed from</p>
            <p>
              <button type="button" className={s.sourceBtn} onClick={() => openSource(c.source_file)}>
                <Icon name="data" size="1em" />
                {fileName(c.source_file)}
              </button>
            </p>
            {c.note && <p className={s.fine}>Defined in {c.note}</p>}
          </div>
        ))}
      </aside>
    </div>
  );
}

/** The claim as written, its standalone numbers set as figures. */
function Statement({ text }: { text: string }) {
  return (
    <>
      {splitNumbers(text).map((p, i) =>
        p.num ? (
          <span key={i} className={s.num}>
            {groupDigits(p.text)}
          </span>
        ) : (
          p.text
        ),
      )}
    </>
  );
}

function BarChart({ figure, index }: { figure: Figure; index: number }) {
  const xKey = figure.spec.x;
  const yKey = figure.spec.y;
  const rows = figure.result || [];
  const bars = rows
    .map((r) => ({ label: String(r[xKey] ?? "—"), value: toNum(r[yKey]) }))
    .filter((b): b is { label: string; value: number } => b.value !== null);
  const max = bars.reduce((m, b) => Math.max(m, b.value), 0) || 1;

  return (
    <figure className={s.chart}>
      <figcaption className={s.chartCaption}>
        <b>Figure {index}.</b>
        {words(yKey)} by {words(xKey)}
      </figcaption>
      <div className={s.bars} role="list">
        {bars.map((b, i) => (
          <div className={s.barRow} key={i} role="listitem">
            <span className={s.barLabel} title={b.label}>
              {b.label}
            </span>
            <span className={s.barTrack} aria-hidden>
              <span className={s.bar} style={{ display: "block", width: `${(b.value / max) * 100}%` }} />
            </span>
            <span className={s.barValue}>{formatNum(b.value)}</span>
          </div>
        ))}
      </div>
      <details className={s.reveal}>
        <summary>Show the query and the rows it returned</summary>
        <div className={s.revealBody}>
          <pre className={s.sql}>{figure.query}</pre>
          <RowsTable rows={rows} />
        </div>
      </details>
    </figure>
  );
}

export function RowsTable({ rows, max = 25 }: { rows: Row[]; max?: number }) {
  if (!rows || rows.length === 0) return <p className={s.fine}>The query returned no rows.</p>;
  const cols = Object.keys(rows[0]);
  return (
    <>
      <div className={s.tableWrap}>
        <table className={s.table}>
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c} className={typeof rows[0][c] === "number" ? s.numCell : undefined}>
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, max).map((r, i) => (
              <tr key={i}>
                {cols.map((c) => (
                  <td key={c} className={typeof r[c] === "number" ? s.numCell : undefined}>
                    {r[c] === null || r[c] === undefined ? "—" : String(r[c])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > max && <p className={s.fine}>Showing {max} of {rows.length} rows.</p>}
    </>
  );
}

function toNum(v: unknown): number | null {
  const n = typeof v === "number" ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

function formatNum(n: number): string {
  return Number.isInteger(n) ? n.toLocaleString("en") : n.toFixed(2);
}

function words(key: string): string {
  return key.replace(/_/g, " ");
}
