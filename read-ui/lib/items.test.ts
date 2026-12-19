import test from "node:test";
import assert from "node:assert/strict";

import { addFile, byQuote, type FileSteps } from "./items";

test("a retry after a failed upload uploads again without adding the file again", async () => {
  const calls: string[] = [];
  let putOk = false;
  Object.assign(globalThis, { window: { location: { origin: "http://localhost:3000" } } });
  globalThis.fetch = (async (url: string, init?: { method?: string }) => {
    calls.push(`${init?.method ?? "GET"} ${url}`);
    if (url === "/api/core/items")
      return Response.json({ item: { id: "i1" }, new: true, upload_url: "https://storage/session" });
    if (url === "https://storage/session") return new Response(null, { status: putOk ? 200 : 503 });
    return Response.json({ item: { id: "i1" } });
  }) as typeof fetch;

  const file = new File(["a,b\n1,2\n"], "catch.csv", { type: "text/csv" });
  const steps: FileSteps = {};
  await assert.rejects(addFile(file, false, steps), /The upload failed \(503\)/);
  putOk = true;
  const r = await addFile(file, false, steps);

  assert.deepEqual(r, { item: { id: "i1" }, new: true });
  assert.deepEqual(calls, [
    "POST /api/core/items", "PUT https://storage/session",
    "PUT https://storage/session", "POST /api/core/items/i1/uploaded",
  ]);
});

test("links stating one quote share a group, in the order they came; one with no quote stands alone", () => {
  const l = (id: string, quote: string) => ({ id, quote });
  const groups = byQuote([l("ke", "Kenya, Mozambique"), l("x", ""), l("mz", "Kenya, Mozambique"), l("y", " ")]);
  assert.deepEqual(groups.map((g) => g.links.map((x) => x.id)), [["ke", "mz"], ["x"], ["y"]]);
});
