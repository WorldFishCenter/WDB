import { Library } from "@/components/items/Library";

/** The Library: every item the reader may see. `?q=` starts it searching (Search everywhere's "see all"). */
export default async function LibraryPage({ searchParams }: { searchParams: Promise<{ q?: string }> }) {
  const { q } = await searchParams;
  return <Library key={q} q={q ?? ""} />;
}
