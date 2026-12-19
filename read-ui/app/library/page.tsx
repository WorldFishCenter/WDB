import { Library } from "@/components/items/Library";
import type { Browse } from "@/lib/search";

type Start = Partial<Pick<Browse, "q" | "type" | "place" | "since">>;

/**
 * The Library: every item the reader may see. `?q=` starts it searching (Search everywhere's "see
 * all"); `?type=`, `?place=` and `?since=` start it filtered (a bar on the Overview).
 */
export default async function LibraryPage({ searchParams }: { searchParams: Promise<Start> }) {
  const start = await searchParams;
  return <Library key={JSON.stringify(start)} start={start} />;
}
