import { Header } from "@/components/Header";
import { MapView } from "@/components/map/MapView";

/** The Map (T40): how the knowledge base a reader may see is structured. `?thing=` or `?item=` opens focused there. */
export default async function MapPage({ searchParams }: { searchParams: Promise<{ thing?: string; item?: string }> }) {
  const { thing, item } = await searchParams;
  return (
    <>
      <Header />
      <MapView thing={thing} item={item} />
    </>
  );
}
