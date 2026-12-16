/** Shared server-side helpers: the caller's Clerk session for the Python API. */

import { auth } from "@clerk/nextjs/server";
import { NextResponse } from "next/server";

/** The signed-in user's session token as an Authorization header; null when signed out. */
export async function sessionHeader(): Promise<{ authorization: string } | null> {
  const token = await (await auth()).getToken();
  return token ? { authorization: `Bearer ${token}` } : null;
}

export function signedOut(): NextResponse {
  return NextResponse.json({ error: "Sign in first." }, { status: 401 });
}
