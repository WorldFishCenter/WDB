import test from "node:test";
import assert from "node:assert/strict";

import {
  cachedQuery,
  call,
  clearClientCache,
  onMutation,
  setSessionUser,
  setTransport,
} from "./coreClient";
import { addFile, byQuote, uploadVersion, type FileSteps, type VersionSteps } from "./items";

test("a retry after a failed upload uploads again without adding the file again", async () => {
  const calls: string[] = [];
  let putOk = false;
  setTransport({
    origin: () => "http://localhost:3000",
    fetch: (async (url: string, init?: { method?: string }) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url === "/api/core/items")
        return Response.json({ item: { id: "i1" }, new: true, upload_url: "https://storage/session" });
      if (url === "https://storage/session") return new Response(null, { status: putOk ? 200 : 503 });
      return Response.json({ item: { id: "i1" } });
    }) as typeof fetch,
  });

  try {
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
  } finally {
    setTransport(null);
  }
});

test("uploadVersion shares the same resumable upload protocol on retry", async () => {
  const calls: string[] = [];
  let putOk = false;
  setTransport({
    origin: () => "http://localhost:3000",
    fetch: (async (url: string, init?: { method?: string }) => {
      calls.push(`${init?.method ?? "GET"} ${url}`);
      if (url === "/api/core/items/i1/versions")
        return Response.json({ file: "catch.abc123.csv", upload_url: "https://storage/v2" });
      if (url === "https://storage/v2") return new Response(null, { status: putOk ? 200 : 502 });
      return Response.json({ item: { id: "i1" } });
    }) as typeof fetch,
  });

  try {
    const file = new File(["a,b\n1,3\n"], "catch.csv", { type: "text/csv" });
    const steps: VersionSteps = {};
    await assert.rejects(uploadVersion("i1", file, steps), /The upload failed \(502\)/);
    putOk = true;
    const r = await uploadVersion("i1", file, steps);
    assert.deepEqual(r, { item: { id: "i1" } });
    assert.deepEqual(calls, [
      "POST /api/core/items/i1/versions",
      "PUT https://storage/v2",
      "PUT https://storage/v2",
      "POST /api/core/items/i1/versions/uploaded",
    ]);
  } finally {
    setTransport(null);
  }
});

test("links stating one quote share a group, in the order they came; one with no quote stands alone", () => {
  const l = (id: string, quote: string) => ({ id, quote });
  const groups = byQuote([l("ke", "Kenya, Mozambique"), l("x", ""), l("mz", "Kenya, Mozambique"), l("y", " ")]);
  assert.deepEqual(groups.map((g) => g.links.map((x) => x.id)), [["ke", "mz"], ["x"], ["y"]]);
});

test("cachedQuery keeps reads per user, preserves identity, and invalidates only matching tags", async () => {
  let reply = { n: 1 };
  setTransport({ fetch: (async () => Response.json(reply)) as typeof fetch });
  const lib = cachedQuery<{ n: number }>("/library", "items");
  const convs = cachedQuery<{ n: number }>("/conversations", "conversations");
  const counts = cachedQuery<{ n: number }>("/admin/counts", "admin");

  try {
    setSessionUser("ana");
    clearClientCache();
    const first = await lib.fetch();
    await convs.fetch();
    await counts.fetch();
    assert.equal(lib.peek(), first);
    assert.equal(await lib.fetch(), first); // unchanged: same object identity

    // A conversation mutation invalidates conversations without wiping /library or /admin/counts.
    let adminNotified = 0;
    const unsubAdmin = onMutation(() => { adminNotified += 1; }, ["items", "admin"]);
    await call("/conversations", { method: "POST", body: {}, invalidates: ["conversations"] });
    assert.equal(convs.peek(), undefined);
    assert.equal(lib.peek(), first);
    assert.notEqual(counts.peek(), undefined);
    assert.equal(adminNotified, 0);

    // An item mutation clears items + admin and notifies admin listeners.
    await call("/items/i1/share", { method: "POST", body: {}, invalidates: ["items", "admin"] });
    unsubAdmin();
    assert.equal(lib.peek(), undefined);
    assert.equal(counts.peek(), undefined);
    assert.equal(adminNotified, 1);

    // Switching users never exposes another user's cached read.
    reply = { n: 2 };
    await lib.fetch();
    setSessionUser("bob");
    assert.equal(lib.peek(), undefined);
    setSessionUser(null);
    await lib.fetch();
    assert.equal(lib.peek(), undefined);
  } finally {
    setTransport(null);
  }
});

test("concurrent GETs for the same path share one request", async () => {
  let fetches = 0;
  let release!: () => void;
  const gate = new Promise<void>((r) => {
    release = r;
  });
  setSessionUser("ana");
  clearClientCache();
  setTransport({
    fetch: (async (_url: string, init?: { method?: string }) => {
      fetches += 1;
      if ((init?.method ?? "GET") === "GET") await gate;
      return Response.json({ ok: true, fetches });
    }) as typeof fetch,
  });

  try {
    const q = cachedQuery<{ ok: boolean }>("/duplicates", "admin");
    const [r1, r2] = await Promise.all([q.fetch(), q.fetch(), Promise.resolve().then(release)]);
    assert.equal(fetches, 1);
    assert.equal(r1, r2);
  } finally {
    setTransport(null);
  }
});

test("a failed GET clears inflight without causing an unhandled rejection", async () => {
  const unhandled: unknown[] = [];
  const onUnhandled = (reason: unknown) => unhandled.push(reason);
  process.on("unhandledRejection", onUnhandled);
  setSessionUser("ana");
  clearClientCache();
  let n = 0;
  setTransport({
    fetch: (async () => {
      n += 1;
      return n === 1
        ? Response.json({ detail: "Not Found" }, { status: 404 })
        : Response.json({ review: 2, duplicates: 1, duplicates_stale: false });
    }) as typeof fetch,
  });

  try {
    await assert.rejects(call("/admin/counts", { tag: "admin" }), /Not Found/);
    await new Promise((r) => setTimeout(r, 0));
    assert.deepEqual(unhandled, []);
    assert.deepEqual(await call("/admin/counts", { tag: "admin" }), {
      review: 2,
      duplicates: 1,
      duplicates_stale: false,
    });
  } finally {
    setTransport(null);
    process.off("unhandledRejection", onUnhandled);
  }
});
