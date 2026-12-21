import test from "node:test";
import assert from "node:assert/strict";

import { deriveAddQueue, getAddSnapshot, resetAddStore, setAddKind, setAddLinks, submitAddText, submitCurrentAdd } from "./addStore";
import {
  hasInFlightWork,
  onPathChange,
  onUserChange,
  resetRuntimeForTests,
  selectActivity,
} from "./appRuntime";
import { activeChatTarget, getChatSnapshot, NEW, resetChatStore, sendMessage, stopMessage } from "./chatStore";
import { setTransport } from "./coreClient";
import { setNavigationAdapter } from "./navigation";
import { getTasksSnapshot, resetTasksStore, runBackgroundTask } from "./tasksStore";

function installMemoryNav(startPath = "/") {
  let path = startPath;
  const navs: { href: string; replace: boolean }[] = [];
  setNavigationAdapter({
    getPath: () => path,
    navigate: (href, replace = false) => {
      navs.push({ href, replace });
      path = href;
    },
  });
  return {
    get path() {
      return path;
    },
    setPath(next: string) {
      path = next;
      onPathChange(next);
    },
    navs,
  };
}

test("chatStore keeps in-flight question across page switch and sets Answer ready when finishing off-page", async () => {
  resetRuntimeForTests();
  onUserChange("ana");
  resetChatStore();
  const nav = installMemoryNav("/");

  let resolvePost!: () => void;
  const gate = new Promise<void>((r) => {
    resolvePost = r;
  });
  setTransport({
    fetch: (async (url: string, init?: { method?: string }) => {
      if (url === "/api/core/conversations" && init?.method === "POST") {
        await gate;
        return Response.json({
          id: "c1",
          title: "Kenya projects",
          document: "",
          document_name: "",
          item: null,
          turns: [{ message: "What projects?", asked: [], reply: {}, brought: null, at: "2026-12-20T00:00:00Z", feedback: null }],
          created: "2026-12-20T00:00:00Z",
          pinned: false,
        });
      }
      return Response.json([]);
    }) as typeof fetch,
  });

  try {
    const p = sendMessage(null, { message: "What projects?", draft: null });
    assert.ok(getChatSnapshot().pending[NEW]);
    assert.deepEqual(activeChatTarget(getChatSnapshot().pending), { href: "/", label: "Answering…", error: false });

    // User switches to /library while the request is still in flight.
    nav.setPath("/library");
    assert.ok(getChatSnapshot().pending[NEW]);
    assert.equal(selectActivity("/library", getChatSnapshot(), getAddSnapshot(), getTasksSnapshot())?.label, "Answering…");

    // Response arrives while user is on /library: no surprise redirect, sets ready notice instead.
    resolvePost();
    await p;
    assert.deepEqual(nav.navs, []);
    assert.equal(getChatSnapshot().pending[NEW], undefined);
    assert.deepEqual(getChatSnapshot().ready, { id: "c1", title: "Kenya projects" });
    assert.equal(getChatSnapshot().cache["c1"]?.id, "c1");
    assert.equal(selectActivity("/library", getChatSnapshot(), getAddSnapshot(), getTasksSnapshot())?.label, "Answer ready");

    // Visiting /c/c1 clears the ready notice automatically.
    nav.setPath("/c/c1");
    assert.equal(getChatSnapshot().ready, null);
  } finally {
    setTransport(null);
    setNavigationAdapter(null);
  }
});

test("stopMessage aborts the in-flight request, clears pending, and restores the message without error", async () => {
  resetRuntimeForTests();
  onUserChange("ana");
  resetChatStore();
  installMemoryNav("/");

  let receivedSignal: AbortSignal | undefined;
  setTransport({
    fetch: ((_url: string, init?: RequestInit) => {
      receivedSignal = init?.signal ?? undefined;
      return new Promise<Response>((_resolve, reject) => {
        receivedSignal?.addEventListener("abort", () => {
          reject(new DOMException("Aborted", "AbortError"));
        });
      });
    }) as typeof fetch,
  });

  try {
    const msg = { message: "Handover Peskas to partners?", draft: null };
    const p = sendMessage(null, msg);
    await Promise.resolve();
    assert.ok(getChatSnapshot().pending[NEW]);
    assert.equal(receivedSignal?.aborted, false);

    stopMessage(null);
    assert.equal(receivedSignal?.aborted, true);
    assert.equal(getChatSnapshot().pending[NEW], undefined);
    assert.equal(activeChatTarget(getChatSnapshot().pending), null);
    assert.deepEqual(getChatSnapshot().restored[NEW], msg);
    assert.equal(getChatSnapshot().announce, "Stopped answering.");

    await p;
    assert.equal(getChatSnapshot().pending[NEW], undefined);
    assert.equal(getChatSnapshot().ready, null);
  } finally {
    setTransport(null);
    setNavigationAdapter(null);
  }
});

test("tasksStore tracks background operations, guards beforeunload, and clears done notice on revisit", async () => {
  resetRuntimeForTests();
  resetTasksStore();
  resetAddStore();
  const nav = installMemoryNav("/review");

  let finish!: () => void;
  const gate = new Promise<void>((r) => {
    finish = r;
  });

  try {
    const p = runBackgroundTask("review", "Approving 2 items…", "/review", () => gate, "Review updated");
    assert.equal(getTasksSnapshot()["review"]?.state, "running");
    assert.equal(hasInFlightWork(getAddSnapshot(), getTasksSnapshot()), true);

    // Switch away while approving; shows running pill, then done pill once finished off-page.
    nav.setPath("/library");
    assert.equal(
      selectActivity("/library", getChatSnapshot(), getAddSnapshot(), getTasksSnapshot())?.label,
      "Approving 2 items…",
    );
    finish();
    await p;
    assert.equal(hasInFlightWork(getAddSnapshot(), getTasksSnapshot()), false);
    assert.deepEqual(getTasksSnapshot()["review"], {
      key: "review",
      label: "Review updated",
      href: "/review",
      state: "done",
    });
    assert.equal(
      selectActivity("/library", getChatSnapshot(), getAddSnapshot(), getTasksSnapshot())?.label,
      "Review updated",
    );

    // Returning to /review clears the done pill.
    nav.setPath("/review");
    assert.equal(getTasksSnapshot()["review"], undefined);
  } finally {
    setNavigationAdapter(null);
  }
});

test("addStore navigates when finishing on /add, surfaces Item added when off-page, and resets on user switch", async () => {
  resetRuntimeForTests();
  onUserChange("ana");
  resetAddStore();
  resetChatStore();
  resetTasksStore();
  const nav = installMemoryNav("/add");

  setTransport({
    fetch: (async () => Response.json({ item: { id: "i9", title: "Field note" }, new: true })) as typeof fetch,
  });

  try {
    // Finishing on /add navigates straight to the created item.
    assert.equal(await submitAddText("note", "Catch rose in Beira."), true);
    assert.deepEqual(nav.navs, [{ href: "/items/i9", replace: false }]);
    assert.equal(getAddSnapshot().lastCreated, null);

    // Finishing after navigating away keeps an off-page "Item added" notice instead of hijacking navigation.
    nav.setPath("/library");
    assert.equal(await submitAddText("idea", "Check Mozambique landings."), true);
    assert.deepEqual(getAddSnapshot().lastCreated, { id: "i9", title: "Field note" });
    assert.equal(
      selectActivity("/library", getChatSnapshot(), getAddSnapshot(), getTasksSnapshot())?.label,
      "Item added",
    );

    // Switching user clears every module-level store at once.
    onUserChange("bea");
    assert.equal(getAddSnapshot().lastCreated, null);
    assert.equal(selectActivity("/library", getChatSnapshot(), getAddSnapshot(), getTasksSnapshot()), null);
  } finally {
    setTransport(null);
    setNavigationAdapter(null);
  }
});

test("deriveAddQueue and submitCurrentAdd own link-batch submission without page round-trips", async () => {
  resetRuntimeForTests();
  onUserChange("ana");
  resetAddStore();
  const posted: unknown[] = [];
  setTransport({
    fetch: (async (_url: string, init?: { body?: BodyInit | null }) => {
      posted.push(JSON.parse(String(init?.body ?? "{}")));
      return Response.json({ item: { id: `i${posted.length}`, title: "Page" }, new: true });
    }) as typeof fetch,
  });

  try {
    setAddKind("link");
    setAddLinks("https://example.org/a\nhttps://example.org/b\nhttps://example.org/a");
    const derived = deriveAddQueue(getAddSnapshot());
    assert.equal(derived.ready, true);
    assert.equal(derived.submitLabel, "Add 2 links");
    assert.equal(await submitCurrentAdd(), true);
    // Allow queued batch promises to settle.
    await new Promise((r) => setTimeout(r, 10));
    assert.equal(posted.length, 2);
    assert.equal(getAddSnapshot().entries.length, 2);
  } finally {
    setTransport(null);
  }
});
