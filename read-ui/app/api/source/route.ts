/**
 * Server-side proxy to wdb_api's read-only `GET /source?path=...` endpoint.
 *
 * Python (`wdb_paths.KnowledgeBase`) is the single owner of `KB_ROOT` and path-traversal
 * sandboxing; Next.js no longer reads `knowledge_base/` from disk directly.
 */

import { NextResponse } from "next/server";
import { proxyApiGet } from "../_proxy";

export async function GET(request: Request) {
  const rel = new URL(request.url).searchParams.get("path");
  if (!rel) {
    return NextResponse.json({ error: "Missing ?path=" }, { status: 400 });
  }
  return proxyApiGet(`/source?path=${encodeURIComponent(rel)}`);
}
