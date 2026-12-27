import Link from "next/link";
import type { Proposed } from "@/lib/contract";
import { cleanQuote } from "@/lib/answerFormat";
import c from "../consult/consult.module.scss";

/**
 * What ideas and proposals in the reader's scope say on the question (architecture §7): each passage
 * quoted with its item's title, authors and date, apart from the answer. Not checked and never a
 * source, so it is not numbered and nothing in the answer rests on it.
 */
export function Proposals({ proposals, id, level: H }: { proposals: Proposed[]; id: string; level: "h2" | "h3" }) {
  return (
    <section className={c.ideas} aria-labelledby={id}>
      <H id={id} className={c.ideasTitle}>
        Proposals say (not checked)
      </H>
      <p className={c.ideasNote}>What ideas and proposals in WDB plan or claim, not checked: nothing above rests on it.</p>
      <ul>
        {proposals.map((p, i) => (
          <li key={i}>
            <q className={c.said}>{cleanQuote(p.quote)}</q>
            <span>
              <Link href={`/items/${p.item}`}>{p.title}</Link>
              {[p.authors.join(", "), p.date, p.location]
                .filter(Boolean)
                .map((x) => `, ${x}`)
                .join("")}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
