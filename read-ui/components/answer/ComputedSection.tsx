"use client";

import { useState } from "react";
import type { Claim, Figure, Row } from "@/lib/contract";
import { isCitationC } from "@/lib/contract";
import {
  chartPoints,
  chartWords,
  columnWords,
  fileName,
  formatCell,
  formatNumber,
  groupDigits,
  headlineNumber,
  niceTicks,
  splitNumbers,
  type ChartPoint,
} from "@/lib/answerFormat";
import { SourceLink } from "../SourceLink";
import { Icon } from "../Icon";
import s from "./answer.module.scss";

/**
 * Figures computed from data (Mode C): the statement as the API wrote it, its standalone numbers
 * set as figures, what one row of the data records, the assumptions it made, and — on request — the exact query
 * and the rows it returned. The dataset behind it sits in the margin.
 */
export function ComputedSection({ claims, figures }: { claims: Claim[]; figures: Figure[] }) {
  return (
    <>
      {claims.map((claim, i) => (
        <ComputedClaim key={i} claim={claim} charted={figures.length > 0} />
      ))}
      {figures.map((figure, i) => (
        <div className={s.row} key={`f${i}`}>
          <div className={s.main}>
            <Chart figure={figure} index={i + 1} />
          </div>
        </div>
      ))}
    </>
  );
}

function ComputedClaim({ claim, charted }: { claim: Claim; charted: boolean }) {
  const statement = claim.text.trim();
  const cites = claim.citations.filter(isCitationC);
  // Several rows hold no single value to set as the figure.
  const headline = cites.some((c) => c.result.length > 1) ? null : headlineNumber(statement);
  const assumptions = cites.flatMap((c) => c.assumptions);

  return (
    <div className={`${s.row} ${s.computed}`}>
      <div className={s.main}>
        <figure className={s.figureBlock}>
          {headline && <p className={s.headline}>{groupDigits(headline)}</p>}
          <figcaption className={headline ? s.caption : s.statement}>
            <Statement text={statement} />
          </figcaption>
        </figure>
        {!charted &&
          cites
            .filter((c) => c.result.length > 1)
            .map((c, i) => <RowsTable key={i} rows={c.result} max={c.result.length} />)}
        {cites.filter((c) => c.grain).map((c, i) => (
          <p className={s.metaLine} key={i}>One row of {c.title || fileName(c.source_file)} is {c.grain}.</p>
        ))}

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
            {cites.map((c, i) => (
              <div key={i} className={s.revealBody}>
                <span className={s.smallHead}>The query</span>
                <pre className={s.sql}>{c.sql}</pre>
                {(charted || c.result.length <= 1) && (
                  <>
                    <span className={s.smallHead}>The rows it returned</span>
                    <RowsTable rows={c.result} />
                  </>
                )}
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
              <SourceLink cite={c} className={s.sourceBtn}>
                <Icon name="data" size="1em" />
                {c.title || fileName(c.source_file)}
              </SourceLink>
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

/** A computed figure: its chart, its values in words, and the query and every row under it (§8). */
export function Chart({ figure, index }: { figure: Figure; index: number }) {
  const { kind, points, rest } = chartPoints(figure);
  const title = `${sentence(columnWords(figure.spec.y))} by ${columnWords(figure.spec.x)}`;
  const said = chartWords(kind, points);

  return (
    <figure className={s.chart}>
      <figcaption className={s.chartCaption}>
        <b>Figure {index}.</b>
        {title}. {said}
      </figcaption>
      {points.length > 0 &&
        (kind === "line" ? <LineChart points={points} label={`${title}. ${said}`} /> : <Bars points={points} />)}
      {rest > 0 && (
        <p className={s.fine}>
          The {points.length} largest are drawn; the table lists all {points.length + rest}.
        </p>
      )}
      <details className={s.reveal}>
        <summary>Show the query and the rows it returned</summary>
        <div className={s.revealBody}>
          <pre className={s.sql}>{figure.query}</pre>
          <RowsTable rows={figure.result} />
        </div>
      </details>
    </figure>
  );
}

function Bars({ points }: { points: ChartPoint[] }) {
  const max = points.reduce((m, b) => Math.max(m, b.value), 0) || 1;
  return (
    <div className={s.bars} role="list">
      {points.map((b, i) => (
        <div className={s.barRow} key={i} role="listitem">
          <span className={s.barLabel} title={b.label}>
            {b.label}
          </span>
          <span className={s.barTrack} aria-hidden>
            <span className={s.bar} style={{ display: "block", width: `${(Math.max(b.value, 0) / max) * 100}%` }} />
          </span>
          <span className={s.barValue}>{formatNumber(b.value)}</span>
        </div>
      ))}
    </div>
  );
}

/** A line over time: an SVG path stretched to the plot (its stroke kept at 2px), HTML for the
 * text and dots so they never stretch. Pointer or arrow keys move a crosshair over the points. */
function LineChart({ points, label }: { points: ChartPoint[]; label: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const ticks = niceTicks(points.map((p) => p.value));
  const [lo, hi] = [ticks[0], ticks[ticks.length - 1]];
  const [a0, a1] = [points[0].at, points[points.length - 1].at];
  const x = (p: ChartPoint) => (a1 === a0 ? 50 : ((p.at - a0) / (a1 - a0)) * 100);
  const y = (v: number) => 100 - ((v - lo) / (hi - lo || 1)) * 100;
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(p)},${y(p.value)}`).join("");
  const last = points.length - 1;
  const shown = hover === null ? null : points[hover];
  const at = (p: ChartPoint) => ({ left: `${x(p)}%`, top: `${y(p.value)}%` });

  const nearest = (pct: number) =>
    points.reduce((best, p, i) => (Math.abs(x(p) - pct) < Math.abs(x(points[best]) - pct) ? i : best), 0);
  const step = (by: number) => setHover((h) => Math.min(last, Math.max(0, (h ?? last) + by)));

  return (
    <div className={s.line}>
      <div
        className={s.plot}
        role="img"
        aria-label={label}
        tabIndex={0}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          setHover(nearest(((e.clientX - r.left) / r.width) * 100));
        }}
        onPointerLeave={() => setHover(null)}
        onFocus={() => setHover(last)}
        onBlur={() => setHover(null)}
        onKeyDown={(e) => {
          if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
          e.preventDefault();
          step(e.key === "ArrowLeft" ? -1 : 1);
        }}
      >
        {ticks.map((t) => (
          <div key={t} className={s.gridLine} style={{ top: `${y(t)}%` }}>
            <span className={s.tick}>{formatNumber(t)}</span>
          </div>
        ))}
        <svg className={s.lineSvg} viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
          <path d={path} />
        </svg>
        {shown && <div className={s.crosshair} style={{ left: `${x(shown)}%` }} />}
        <span className={s.dot} style={at(shown ?? points[last])} />
        {shown ? (
          <span className={`${s.tooltip} ${x(shown) > 60 ? s.tooltipLeft : ""}`} style={{ left: `${x(shown)}%` }}>
            <b>{formatNumber(shown.value)}</b> {shown.label}
          </span>
        ) : (
          <span className={s.endLabel} style={at(points[last])}>
            {formatNumber(points[last].value)}
          </span>
        )}
      </div>
      <div className={s.xAxis} aria-hidden>
        <span>{points[0].label}</span>
        {last > 0 && <span>{points[last].label}</span>}
      </div>
    </div>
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
                  {columnWords(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, max).map((r, i) => (
              <tr key={i}>
                {cols.map((c) => (
                  <td key={c} className={typeof r[c] === "number" ? s.numCell : undefined}>
                    {formatCell(c, r[c])}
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

function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}
