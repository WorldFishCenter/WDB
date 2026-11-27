/**
 * Shared server-side GET proxy helper forwarding read-only requests to `wdb_api`.
 */

import { NextResponse } from "next/server";

const API_URL = process.env.WDB_API_URL || "http://127.0.0.1:8000";

export async function proxyApiGet(upstreamPath: string): Promise<NextResponse> {
  let upstream: Response;
  try {
    upstream = await fetch(`${API_URL}${upstreamPath}`, {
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
