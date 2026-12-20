import test from "node:test";
import assert from "node:assert/strict";

import {
  activeChatTarget,
  getChatSnapshot,
  NEW,
  onChatPathChange,
  resetChatStore,
  sendMessage,
  setChatNavigator,
} from "./chatStore";
import { setCurrentUserId } from "./items";
import { getTasksSnapshot, onTasksPathChange, resetTasksStore, runBackgroundTask } from "./tasksStore";

test("chatStore keeps in-flight question across page switch and sets Answer ready when finishing off-page", async () => {
  setCurrentUserId("ana");
  resetChatStore();
  let navs: string[] = [];
  setChatNavigator((href) => navs.push(href));

  let resolvePost!: () => void;
  const gate = new Promise<void>((r) => {
    resolvePost = r;
  });
  Object.assign(globalThis, { window: { location: { pathname: "/" } } });
  globalThis.fetch = (async (url: string, init?: { method?: string }) => {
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
  }) as typeof fetch;

  const p = sendMessage(null, { message: "What projects?", draft: null });
  assert.ok(getChatSnapshot().pending[NEW]);
  assert.deepEqual(activeChatTarget(getChatSnapshot().pending), { href: "/", label: "Answering…", error: false });

  // User switches to /library while the request is still in flight.
  (globalThis.window as { location: { pathname: string } }).location.pathname = "/library";
  onChatPathChange("/library");
  assert.ok(getChatSnapshot().pending[NEW]);

  // Response arrives while user is on /library: no surprise redirect, sets ready notice instead.
  resolvePost();
  await p;
  assert.deepEqual(navs, []);
  assert.equal(getChatSnapshot().pending[NEW], undefined);
  assert.deepEqual(getChatSnapshot().ready, { id: "c1", title: "Kenya projects" });
  assert.equal(getChatSnapshot().cache["c1"]?.id, "c1");

  // Visiting /c/c1 clears the ready notice automatically.
  onChatPathChange("/c/c1");
  assert.equal(getChatSnapshot().ready, null);
});

test("tasksStore tracks background operations across pages and clears done notice on revisit", async () => {
  resetTasksStore();
  let finish!: () => void;
  const gate = new Promise<void>((r) => {
    finish = r;
  });
  Object.assign(globalThis, { window: { location: { pathname: "/review" } } });

  const p = runBackgroundTask("review", "Approving 2 items…", "/review", () => gate, "Review updated");
  assert.equal(getTasksSnapshot()["review"]?.state, "running");

  // Switch away while approving; finishes off-page -> stays visible as done.
  (globalThis.window as { location: { pathname: string } }).location.pathname = "/library";
  finish();
  await p;
  assert.deepEqual(getTasksSnapshot()["review"], {
    key: "review",
    label: "Review updated",
    href: "/review",
    state: "done",
  });

  // Returning to /review clears the done pill.
  onTasksPathChange("/review");
  assert.equal(getTasksSnapshot()["review"], undefined);
});
