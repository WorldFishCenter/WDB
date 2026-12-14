/**
 * Shared server-side helpers: the caller's Clerk session for the Python services, and a GET proxy
 * forwarding read-only requests to `wdb_api`.
 */

import { auth } from "@clerk/nextjs/server";
import { NextResponse } from "next/server";

const API_URL = process.env.WDB_API_URL || "http://127.0.0.1:8000";

/** The signed-in user's session token as an Authorization header; null when signed out. */
export async function sessionHeader(): Promise<{ authorization: string } | null> {
  const token = await (await auth()).getToken();
  return token ? { authorization: `Bearer ${token}` } : null;
}

export function signedOut(): NextResponse {
  return NextResponse.json({ error: "Sign in first." }, { status: 401 });
}

export async function proxyApiGet(upstreamPath: string): Promise<NextResponse> {
  const session = await sessionHeader();
  if (!session) return signedOut();

  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}${upstreamPath}`, {
      headers: session,
      cache: "no-store",
      signal: AbortSignal.timeout(15_000),
    });
  } catch {
    return NextResponse.json(
      {
        error: `Could not reach the WDB API at ${API_URL}. Start it with: uv run uvicorn wdb_api.app:app`,
      },
      { status: 502 },
    );
  }

  const body = await upstream.json().catch(() => ({ error: `WDB API error (${upstream.status})` }));
  return NextResponse.json(body, { status: upstream.status });
}
