import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";

// Only admins review. The API refuses a member anyway (403); this keeps members off the page.
export default async function ReviewLayout({ children }: { children: React.ReactNode }) {
  const { sessionClaims } = await auth();
  if (sessionClaims?.metadata?.role !== "admin") redirect("/add");
  return children;
}
