import test from "node:test";
import assert from "node:assert/strict";

import { addFile, byQuote, call, lastSeen, onMutation, type FileSteps } from "./items";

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

test("a read is kept per user to show again, the same reply is the same object, and a change forgets them", async () => {
  let reply = { n: 1 };
  globalThis.fetch = (async () => Response.json(reply)) as typeof fetch;
  const as = (id: string | null) => Object.assign(globalThis, { Clerk: { user: id && { id } } });

  as("ana");
  const first = await call<{ n: number }>("/library");
  assert.equal(lastSeen("/library"), first);
  assert.equal(await call("/library"), first); // unchanged: the same object, so nothing draws again
  as("bob");
  assert.equal(lastSeen("/library"), undefined); // never another reader's
  as(null);
  await call("/library");
  assert.equal(lastSeen("/library"), undefined); // nobody signed in: nothing kept

  as("ana");
  reply = { n: 2 };
  assert.deepEqual(await call("/library"), { n: 2 });
  await call("/items/i1/share", { method: "POST", body: {} });
  assert.equal(lastSeen("/library"), undefined);
});

test("concurrent GETs for the same path share one request and mutations notify listeners", async () => {
  let fetches = 0;
  let release!: () => void;
  const gate = new Promise<void>((r) => {
    release = r;
  });
  Object.assign(globalThis, { Clerk: { user: { id: "ana" } } });
  globalThis.fetch = (async (_url: string, init?: { method?: string }) => {
    fetches += 1;
    if ((init?.method ?? "GET") === "GET") await gate;
    return Response.json({ ok: true, fetches });
  }) as typeof fetch;

  const p1 = call<{ ok: boolean }>("/duplicates");
  const p2 = call<{ ok: boolean }>("/duplicates");
  release();
  const [r1, r2] = await Promise.all([p1, p2]);
  assert.equal(fetches, 1);
  assert.equal(r1, r2);

  let notified = 0;
  const unsub = onMutation(() => {
    notified += 1;
  });
  await call("/items/i1/approve", { method: "POST", body: {} });
  unsub();
  assert.equal(notified, 1);
});

test("a failed GET clears inflight without causing an unhandled rejection", async () => {
  const unhandled: unknown[] = [];
  const onUnhandled = (reason: unknown) => unhandled.push(reason);
  process.on("unhandledRejection", onUnhandled);
  try {
    Object.assign(globalThis, { Clerk: { user: { id: "ana" } } });
    let n = 0;
    globalThis.fetch = (async () => {
      n += 1;
      return n === 1
        ? Response.json({ detail: "Not Found" }, { status: 404 })
        : Response.json({ review: 2, duplicates: 1, duplicates_stale: false });
    }) as typeof fetch;

    await assert.rejects(call("/admin/counts"), /Not Found/);
    await new Promise((r) => setTimeout(r, 0));
    assert.deepEqual(unhandled, []);
    // Subsequent call is not stuck on the failed inflight entry.
    assert.deepEqual(await call("/admin/counts"), { review: 2, duplicates: 1, duplicates_stale: false });
  } finally {
    process.off("unhandledRejection", onUnhandled);
  }
});
