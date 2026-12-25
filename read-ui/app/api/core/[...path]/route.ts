/**
 * Same-origin proxy to the new core's routes on `wdb_api` (add, item pages, review): forwards method,
 * query, JSON body and the user's Clerk session token, and returns the response as it came.
 */

import { NextRequest, NextResponse } from "next/server";
import { sessionHeader, signedOut } from "../../_proxy";

const API_URL = process.env.WDB_API_URL || "http://127.0.0.1:8000";
// Match the 5-minute upstream timeout so long draft openings are not cut off by Vercel's default.
export const maxDuration = 300;

async function proxy(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path } = await ctx.params;
  const session = await sessionHeader();
  if (!session) return signedOut();

  const init: RequestInit = {
    method: req.method,
    headers: { ...session, "content-type": "application/json" },
    // Forward client disconnects (e.g. clicking Stop) alongside the 5-minute upstream timeout.
    signal: AbortSignal.any([req.signal, AbortSignal.timeout(300_000)]),
    // An original's download is a redirect to storage: the browser follows it, the file never passes here.
    redirect: "manual",
  };
  if (req.method !== "GET") init.body = await req.text();

  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}/${path.join("/")}${new URL(req.url).search}`, init);
  } catch {
    if (req.signal.aborted) {
      return new NextResponse(null, { status: 499 });
    }
    // Where it looked and how to start it go to the server log; the person reads a plain message.
    console.error(`Could not reach the WDB API at ${API_URL}. Start it with: uv run uvicorn wdb_api.app:app`);
    return NextResponse.json({ detail: "WDB could not be reached. Try again in a moment." }, { status: 502 });
  }
  const location = upstream.headers.get("location");
  if (upstream.status >= 300 && upstream.status < 400 && location) {
    return NextResponse.redirect(location, upstream.status);
  }
  // A 204 (a deletion) carries no body; Response refuses one.
  return new NextResponse(upstream.status === 204 ? null : await upstream.arrayBuffer(), {
    status: upstream.status,
    headers: { "content-type": upstream.headers.get("content-type") || "application/json" },
  });
}

export { proxy as GET, proxy as POST, proxy as PATCH, proxy as DELETE };
