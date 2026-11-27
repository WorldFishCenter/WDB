import type { Mode, RouterAnswer } from "@/lib/contract";
import { plural, type Coverage } from "@/lib/answerFormat";
import s from "./answer.module.scss";

const SEARCHED: Record<Mode, string> = { B: "Documents", C: "Datasets", A: "Knowledge graph" };

/**
 * The rail beside the answer: what the answer contains (and a way to each part), how to read its
 * marks, and where WDB looked. On narrower screens it moves below the answer.
 */
export function Outline({ answer, cov, refusal }: { answer: RouterAnswer; cov: Coverage; refusal: boolean }) {
  const grounded = new Set(answer.modes_grounded);
  const candidates = new Set((answer.unanswered_detail ?? []).flatMap((u) => u.candidates)).size;
  const fired = [...new Set(answer.routes.map((r) => r.mode))];

  return (
    <>
      {!refusal && (
        <nav className={s.outlineBlock} aria-label="In this answer">
          <h2 className={s.outlineTitle}>In this answer</h2>
          <ul className={s.outlineNav}>
            {cov.missing > 0 && (
              <OutlineLink href="#not-found" sq={s.sqMissing} label="Not found" count={cov.missing} />
            )}
            {cov.computed > 0 && (
              <OutlineLink href="#computed" sq={s.sqData} label="Computed figures" count={cov.computed} />
            )}
            {cov.passages > 0 && (
              <OutlineLink href="#written" sq={s.sqDoc} label="Written answer" count={cov.passages} />
            )}
            {cov.links > 0 && (
              <OutlineLink href="#connections" sq={s.sqGraph} label="How it connects" count={cov.links} />
            )}
          </ul>
        </nav>
      )}

      <div className={s.outlineBlock}>
        <h2 className={s.outlineTitle}>How to read it</h2>
        <ul className={s.keyList}>
          <KeyItem sq={s.sqDoc} label="From documents" desc="a quoted passage, numbered" />
          <KeyItem sq={s.sqData} label="Computed from data" desc="with its query and rows" />
          <KeyItem sq={s.sqGraph} label="Graph link" desc="a recorded relationship" />
          <KeyItem sq={s.sqInferred} label="Inferred" desc="a lead, not a stated fact" />
          <KeyItem sq={s.sqMissing} label="Not found" desc="not in the knowledge base" />
        </ul>
      </div>

      {fired.length > 0 && (
        <div className={s.outlineBlock}>
          <h2 className={s.outlineTitle}>Where WDB looked</h2>
          <ul className={s.searched}>
            {(["B", "C", "A"] as Mode[])
              .filter((m) => fired.includes(m))
              .map((m) => (
                <li key={m}>
                  {SEARCHED[m]}{" "}
                  <span>
                    ·{" "}
                    {grounded.has(m)
                      ? "found"
                      : m === "A" && answer.verdict === "VERIFIED_NEGATIVE"
                        ? "checked, no link"
                        : m === "C" && candidates > 1
                          ? `${candidates} possible tables`
                          : "nothing found"}
                  </span>
                </li>
              ))}
          </ul>
        </div>
      )}
    </>
  );
}

function OutlineLink({ href, sq, label, count }: { href: string; sq: string; label: string; count: number }) {
  return (
    <li>
      <a className={s.outlineLink} href={href}>
        <span className={`${s.sq} ${sq}`} aria-hidden />
        {label}
        <span className={s.outlineCount}>{count.toLocaleString("en")}</span>
      </a>
    </li>
  );
}

function KeyItem({ sq, label, desc }: { sq: string; label: string; desc: string }) {
  return (
    <li className={s.keyItem}>
      <span className={`${s.sq} ${sq}`} aria-hidden />
      {label}
      <span className={s.keyDesc}>{desc}</span>
    </li>
  );
}

/** "Drawn from 6 document passages, 1 computed figure and 40 graph links." */
export function CoverageLine({ cov }: { cov: Coverage }) {
  const parts: { sq: string; text: string }[] = [];
  if (cov.passages) parts.push({ sq: s.sqDoc, text: plural(cov.passages, "document passage") });
  if (cov.computed) parts.push({ sq: s.sqData, text: plural(cov.computed, "computed figure") });
  if (cov.links) parts.push({ sq: s.sqGraph, text: plural(cov.links, "graph link") });
  if (parts.length === 0) return null;

  return (
    <p className={s.coverage}>
      Drawn from{" "}
      {parts.map((p, i) => (
        <span key={p.text}>
          <span className={s.coverItem}>
            <span className={`${s.sq} ${p.sq}`} aria-hidden />
            {p.text}
          </span>
          {i < parts.length - 2 ? ", " : i === parts.length - 2 ? " and " : "."}
        </span>
      ))}
      {cov.missing > 0 && (
        <>
          {" "}
          <span className={s.coverItem}>
            <span className={`${s.sq} ${s.sqMissing}`} aria-hidden />
            {plural(cov.missing, "part")} not found.
          </span>
        </>
      )}
    </p>
  );
}
