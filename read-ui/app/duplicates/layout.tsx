import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

// Only admins review duplicates. The API refuses a member anyway (403); this keeps members off the page.
export default async function DuplicatesLayout({ children }: { children: React.ReactNode }) {
  const { sessionClaims } = await auth();
  if (sessionClaims?.metadata?.role !== "admin") redirect("/");
  return children;
}
