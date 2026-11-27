/**
 * Server-side proxy to wdb_api's read-only `GET /graph` endpoint.
 */

import { proxyApiGet } from "../_proxy";

export async function GET() {
  return proxyApiGet("/graph");
}
