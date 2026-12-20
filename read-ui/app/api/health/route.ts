/**
 * Proxy to the Phase-A1 API's `/health`, so the UI can honestly show which backend it is talking
 * to (Replay vs Live) and whether the API is reachable at all. Server-side, same-origin.
 */

import { NextResponse } from "next/server";
import { APP_VERSION } from "@/lib/version";

const API_URL = process.env.WDB_API_URL || "http://127.0.0.1:8000";

export async function GET() {
  try {
    // 15 s: deployed, the API scales to zero and its cold start takes about 5 s.
    const res = await fetch(`${API_URL}/health`, { signal: AbortSignal.timeout(15_000) });
    if (!res.ok) {
      return NextResponse.json({ ok: false, target: API_URL, web_version: APP_VERSION }, { status: 200 });
    }
    const data = await res.json();
    return NextResponse.json({ ok: true, target: API_URL, web_version: APP_VERSION, ...data });
  } catch {
    return NextResponse.json({ ok: false, target: API_URL, web_version: APP_VERSION }, { status: 200 });
  }
}
