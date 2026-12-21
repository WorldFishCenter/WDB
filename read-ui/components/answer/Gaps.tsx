import Link from "next/link";
import type { RouterAnswer, UnansweredCode, UnansweredDetail } from "@/lib/contract";
import { fileName, matchedNames } from "@/lib/answerFormat";
import { Icon } from "../Icon";
import s from "./answer.module.scss";

/** One unanswered part, as the API typed it (or its plain string when no detail came back). */
type Gap = Pick<UnansweredDetail, "part" | "detail" | "text" | "candidates"> & { code?: UnansweredCode };

function gapsOf(answer: RouterAnswer): Gap[] {
  const details = answer.unanswered_detail ?? [];
  if (details.length > 0) return details;
  return answer.unanswered.map((text) => ({ text, part: "", detail: "", candidates: [] }));
}

const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

export function GapList({ gaps, question }: { gaps: Gap[]; question: string }) {
  return (
    <ul className={s.missingList}>
      {gaps.map((g, i) => {
        // The part is often the whole question when the router could not split it; don't repeat it.
        const part = g.part && !same(g.part, question) ? g.part : "";
        return (
          <li key={i} className={s.missingItem}>
            {part && <div className={s.missingPart}>{part}</div>}
            <div className={part ? s.missingDetail : s.missingReason}>{g.part ? g.detail : g.text}</div>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Parts of a grounded answer the knowledge base could not answer. Shown before the answer, never
 * in a footer, so absence is never mistaken for a complete answer.
 */
export function NotFound({ answer, scope = "" }: { answer: RouterAnswer; scope?: string }) {
  const gaps = gapsOf(answer);
  return (
    <section id={`${scope}not-found`} className={s.row} aria-labelledby={`${scope}not-found-title`}>
      <div className={s.main}>
        <div className={s.missing}>
          <h2 id={`${scope}not-found-title`} className={s.missingTitle}>
            <span className={`${s.sq} ${s.sqMissing}`} aria-hidden />
            Not in the knowledge base
          </h2>
          <GapList gaps={gaps} question={answer.question} />
        </div>
      </div>
      <aside className={s.side}>
        <div className={`${s.sideNote} ${s.sideNoteMissing}`}>
          <p>WDB answers only from its own sources. Nothing was made up for these parts.</p>
        </div>
      </aside>
    </section>
  );
}

/**
 * An answer with no claim and no figure. Two different truths: VERIFIED_NEGATIVE — the graph was
 * checked and records no connection, a correct "no" — and UNGROUNDED, where the knowledge base
 * does not cover the question. Both are honest; only one is a refusal.
 */
export function Refusal({ answer, scope = "" }: { answer: RouterAnswer; scope?: string }) {
  const negative = answer.verdict === "VERIFIED_NEGATIVE";
  const gaps = gapsOf(answer);
  const candidates = [...new Set(gaps.flatMap((g) => g.candidates))];
  const disambiguate = candidates.length > 0;
  // The data is there; computing from it failed. Not a gap in the knowledge base.
  const failed = gaps.length > 0 && gaps.every((g) => g.code === "EXECUTION_FAILED");
  const matched = matchedNames(answer);
  const partialTopic = !negative && !disambiguate && !failed && matched.length > 0;
  const matchedList = matched.join(", ");

  const title = negative
    ? "Checked: the knowledge graph records no such connection"
    : disambiguate
      ? "This question could mean more than one dataset"
      : failed
        ? "WDB could not compute this"
        : partialTopic
          ? "The knowledge base doesn’t answer this specifically"
          : "The knowledge base doesn’t cover this";
  const lead = negative
    ? "The graph was searched for a direct link and for any path of two steps or fewer. There is none, so the answer is no. This is a checked result, not missing coverage."
    : disambiguate
      ? "Nothing was computed, because the question matches several tables. Ask again and name the country or dataset you mean."
      : failed
        ? "A dataset holds this, but the query WDB wrote for it failed twice, so nothing is shown rather than a guessed number. Asking another way, or naming the measure you want, usually helps."
        : partialTopic
          ? `The knowledge base holds material on ${matchedList}, but no document, dataset or recorded link directly answers this question, so WDB returns nothing rather than inventing an answer.`
          : "No document, dataset or recorded link answers it, so WDB returns nothing rather than inventing an answer.";

  return (
    <section className={`${s.row} ${s.refusal}`} aria-labelledby={`${scope}refusal-title`}>
      <div className={s.main}>
        <h2 id={`${scope}refusal-title`} className={s.refusalTitle}>
          {title}
        </h2>
        <p className={s.refusalLead}>{lead}</p>
        {candidates.length > 0 && (
          <>
            <p className={s.smallHead}>It could mean any of these tables</p>
            <ul className={s.candidates}>
              {candidates.map((c) => (
                <li key={c}>
                  <Icon name="data" size="1em" />
                  {fileName(c)}
                </li>
              ))}
            </ul>
          </>
        )}
        {gaps.length > 0 && (
          <details className={s.reveal}>
            <summary>What WDB checked</summary>
            <div className={s.revealBody}>
              {gaps.map((g, i) => (
                <p key={i} className={s.fine}>
                  {g.part ? g.detail : g.text}
                </p>
              ))}
            </div>
          </details>
        )}
      </div>
      <aside className={s.side}>
        <div className={`${s.sideNote} ${s.sideNoteRefusal}`}>
          <p>
            {negative ? (
              <>
                A checked “no” is an answer. If you expected a link, the source notes may not state it yet:{" "}
                <Link href="/add">add what states it</Link>.
              </>
            ) : disambiguate ? (
              "Each of these tables could hold the answer. Ask again with the country or dataset named, and WDB can compute it."
            ) : failed ? (
              "Nothing is missing from the knowledge base here: the dataset is in it."
            ) : partialTopic ? (
              <>
                Ask a follow-up in this conversation to explore what WDB holds on {matchedList}, or if the missing
                detail should be covered, <Link href="/add">add it</Link>.
              </>
            ) : (
              <>
                If this should be covered, the material may not be in the knowledge base yet:{" "}
                <Link href="/add">add it</Link>.
              </>
            )}
          </p>
        </div>
      </aside>
    </section>
  );
}
