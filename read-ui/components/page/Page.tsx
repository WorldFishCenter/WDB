import type { ReactNode } from "react";
import { Header } from "@/components/Header";
import p from "./page.module.scss";

/**
 * The one page shell: the top bar, then a title, its lead and the page's sections in one width.
 * `above` sits over the title (an item's facts); with no `title`, the page starts with its children.
 */
export function Page({ title, lead, above, width = "narrow", children }: {
  title?: ReactNode;
  lead?: ReactNode;
  above?: ReactNode;
  width?: "narrow" | "wide";
  children?: ReactNode;
}) {
  return (
    <>
      <Header />
      <main className={`${p.page} ${width === "wide" ? p.wide : ""}`}>
        {(title || above) && (
          <div className={p.head}>
            {above}
            {title && <h1 className={p.title}>{title}</h1>}
            {lead && <p className={p.lead}>{lead}</p>}
          </div>
        )}
        {children}
      </main>
    </>
  );
}

/** A part of a page: a heading, an optional line on what it holds, then its content. */
export function Section({ title, hint, id, className = "", children }: {
  title: ReactNode;
  hint?: ReactNode;
  id: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={`${p.section} ${className}`} aria-labelledby={id}>
      <h2 id={id} className={p.sectionTitle}>{title}</h2>
      {hint && <p className={p.hint}>{hint}</p>}
      {children}
    </section>
  );
}

/** Something is on its way: said in words, beside a quiet ring. */
export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <p className={p.loading} role="status">
      <span className={p.spinner} aria-hidden />
      {children}
    </p>
  );
}

/** A list with nothing in it: what will appear here and, if there is one, what to do next. */
export function Empty({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className={p.empty}>
      <strong>{title}</strong>
      {children && <p>{children}</p>}
      {action}
    </div>
  );
}

/** Something failed: what, and the server's words on why. */
export function Problem({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className={p.problem} role="alert">
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}
