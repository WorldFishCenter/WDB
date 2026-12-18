import { Header } from "@/components/Header";
import { MapView } from "@/components/map/MapView";

/** The Map (T40): how the knowledge base a reader may see is structured. */
export default function MapPage() {
  return (
    <>
      <Header />
      <MapView />
    </>
  );
}
