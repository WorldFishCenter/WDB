import type { Mode, RouterAnswer } from "@/lib/contract";
import { plural, type Coverage } from "@/lib/answerFormat";
import s from "./answer.module.scss";

const SEARCHED: Record<Mode, string> = { B: "Documents", C: "Datasets", A: "Knowledge graph" };

/**
 * The rail beside the answer: what the answer contains (and a way to each part), and where WDB
 * looked. On narrower screens it moves below the answer.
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
              <OutlineLink href="#not-found" sq={s.sqMissing} label="Not in the knowledge base" count={cov.missing} />
            )}
            {cov.computed > 0 && (
              <OutlineLink href="#computed" sq={s.sqData} label="Computed from the data" count={cov.computed} />
            )}
            {cov.passages > 0 && (
              <OutlineLink href="#written" sq={s.sqDoc} label="From the documents" count={cov.passages} />
            )}
            {cov.links > 0 && (
              <OutlineLink href="#connections" sq={s.sqGraph} label="How it connects" count={cov.links} />
            )}
          </ul>
        </nav>
      )}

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

/** "Based on 6 quoted passages, 1 computed figure and 40 recorded links. 1 part not found." */
export function CoverageLine({ cov }: { cov: Coverage }) {
  const parts: string[] = [];
  if (cov.passages) parts.push(plural(cov.passages, "quoted passage"));
  if (cov.computed) parts.push(plural(cov.computed, "computed figure"));
  if (cov.links) parts.push(plural(cov.links, "recorded link"));
  if (parts.length === 0) return null;
  const list = parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}` : parts[0];

  return (
    <p className={s.coverage}>
      Based on {list}.{cov.missing > 0 && ` ${plural(cov.missing, "part")} not in the knowledge base.`}
    </p>
  );
}
