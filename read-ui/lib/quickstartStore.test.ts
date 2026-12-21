import test from "node:test";
import assert from "node:assert/strict";

import {
  checklistProgress,
  closeWelcome,
  dismissChecklist,
  evaluateWelcomeOnLoad,
  getQuickstartSnapshot,
  markQuickstartStep,
  onQuickstartPathChange,
  openWelcome,
  resetChecklist,
  resetQuickstartForTests,
  syncQuickstartUser,
} from "./quickstartStore";

function installMemoryStorage() {
  const data = new Map<string, string>();
  const localStorage = {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => {
      data.set(k, v);
    },
    removeItem: (k: string) => {
      data.delete(k);
    },
    clear: () => {
      data.clear();
    },
    key: (i: number) => [...data.keys()][i] ?? null,
    get length() {
      return data.size;
    },
  } as Storage;
  (globalThis as { window?: { localStorage: Storage } }).window = { localStorage };
  return data;
}

test("brand-new user on Ask sees the Welcome dialog once; closing persists welcomeSeen", () => {
  installMemoryStorage();
  resetQuickstartForTests();

  syncQuickstartUser("user_new");
  evaluateWelcomeOnLoad("/", 0);
  assert.equal(getQuickstartSnapshot().welcomeOpen, true);
  assert.equal(getQuickstartSnapshot().welcomeSeen, false);

  closeWelcome();
  assert.equal(getQuickstartSnapshot().welcomeOpen, false);
  assert.equal(getQuickstartSnapshot().welcomeSeen, true);

  // Reloading for the same user must not auto-open the Welcome dialog again.
  resetQuickstartForTests();
  syncQuickstartUser("user_new");
  evaluateWelcomeOnLoad("/", 0);
  assert.equal(getQuickstartSnapshot().welcomeOpen, false);
  assert.equal(getQuickstartSnapshot().welcomeSeen, true);

  // Explicitly opening from the Help menu still works anytime.
  openWelcome();
  assert.equal(getQuickstartSnapshot().welcomeOpen, true);
});

test("returning user with existing conversations silently skips the Welcome dialog", () => {
  installMemoryStorage();
  resetQuickstartForTests();

  syncQuickstartUser("user_existing");
  evaluateWelcomeOnLoad("/", 3);
  const snap = getQuickstartSnapshot();
  assert.equal(snap.welcomeOpen, false);
  assert.equal(snap.welcomeSeen, true);
  assert.equal(snap.done.ask, true);
});

test("checklist tracks real actions, auto-hides when finished, and isolates users", () => {
  installMemoryStorage();
  resetQuickstartForTests();

  syncQuickstartUser("user_a");
  assert.deepEqual(checklistProgress(getQuickstartSnapshot()), {
    completed: 1,
    total: 5,
    allDone: false,
    visible: true,
  });

  onQuickstartPathChange("/map");
  onQuickstartPathChange("/add");
  markQuickstartStep("search");
  assert.equal(checklistProgress(getQuickstartSnapshot()).completed, 4);

  markQuickstartStep("ask");
  assert.deepEqual(checklistProgress(getQuickstartSnapshot()), {
    completed: 5,
    total: 5,
    allDone: true,
    visible: false,
  });

  // Switching to another user starts fresh for them.
  syncQuickstartUser("user_b");
  assert.deepEqual(checklistProgress(getQuickstartSnapshot()), {
    completed: 1,
    total: 5,
    allDone: false,
    visible: true,
  });

  dismissChecklist();
  assert.equal(checklistProgress(getQuickstartSnapshot()).visible, false);

  resetChecklist();
  assert.equal(checklistProgress(getQuickstartSnapshot()).visible, true);
});

test("cold-load path change before hydration is recorded once the user hydrates", () => {
  installMemoryStorage();
  resetQuickstartForTests();

  onQuickstartPathChange("/map");
  assert.equal(getQuickstartSnapshot().done.map, false);

  syncQuickstartUser("user_cold");
  assert.equal(getQuickstartSnapshot().done.map, true);

  // Re-reading from storage confirms the step was persisted.
  resetQuickstartForTests();
  syncQuickstartUser("user_cold");
  assert.equal(getQuickstartSnapshot().done.map, true);
});

test("evaluateWelcomeOnLoad before hydration does not suppress auto-open once hydrated", () => {
  installMemoryStorage();
  resetQuickstartForTests();

  evaluateWelcomeOnLoad("/", 0);
  assert.equal(getQuickstartSnapshot().welcomeOpen, false);

  syncQuickstartUser("user_race");
  evaluateWelcomeOnLoad("/", 0);
  assert.equal(getQuickstartSnapshot().welcomeOpen, true);
});
