"use client";

import Link from "next/link";
import { asOf } from "@/lib/answerFormat";

/**
 * A citation's source: a link to its item page, or just its name when it names no item; then when
 * its content is from, so a reader sees how current the evidence is.
 */
export function SourceLink({
  cite,
  className,
  children,
}: {
  cite: { item?: string; source_file: string; as_of?: string };
  className?: string;
  children: React.ReactNode;
}) {
  const date = cite.as_of && <span className="wf-asof"> · as of {asOf(cite.as_of)}</span>;
  if (!cite.item) return <><span className={className}>{children}</span>{date}</>;
  return (
    <>
      <Link href={`/items/${cite.item}`} className={className} title={`Open ${cite.source_file}`}>
        {children}
      </Link>
      {date}
    </>
  );
}
