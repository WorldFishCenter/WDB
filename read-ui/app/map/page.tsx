import { Header } from "@/components/Header";
import { MapView } from "@/components/map/MapView";

/** The Map (T40): how the knowledge base a reader may see is structured. `?thing=` opens on that thing. */
export default async function MapPage({ searchParams }: { searchParams: Promise<{ thing?: string }> }) {
  const { thing } = await searchParams;
  return (
    <>
      <Header />
      <MapView thing={thing} />
    </>
  );
}
