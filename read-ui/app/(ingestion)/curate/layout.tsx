import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

// Only admins curate. The ingestion service refuses a member's curator action anyway (403);
// this just keeps members off a page where every button would fail.
export default async function CurateLayout({ children }: { children: React.ReactNode }) {
  const { sessionClaims } = await auth();
  if (sessionClaims?.metadata?.role !== "admin") redirect("/contribute");
  return children;
}
