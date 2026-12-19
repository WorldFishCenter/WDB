import Link from "next/link";
import { Section } from "@/components/page/Page";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** On an idea's page: open the conversation window with the idea brought as its draft (architecture §7.1). */
export function ConsultAbout({ id }: { id: string }) {
  return (
    <Section id="consult" title="Consult about this idea">
      <p className={x.body}>
        Talk it through with the knowledge base: what was done before, who worked on it, what data exists and
        what is missing, each fact cited. Only you see the conversation; the idea stays as private as it is.
      </p>
      <div className={x.actions}>
        <Link href={`/?about=${id}`} className={`${s.btn} ${s.primary}`}>
          Consult about this
        </Link>
      </div>
    </Section>
  );
}
