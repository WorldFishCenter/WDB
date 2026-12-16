"use client";

import Link from "next/link";

/** A citation's source: a link to its item page, or just its name when it names no item. */
export function SourceLink({
  cite,
  className,
  children,
}: {
  cite: { item?: string; source_file: string };
  className?: string;
  children: React.ReactNode;
}) {
  if (!cite.item) return <span className={className}>{children}</span>;
  return (
    <Link href={`/items/${cite.item}`} className={className} title={`Open ${cite.source_file}`}>
      {children}
    </Link>
  );
}
