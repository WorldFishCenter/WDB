import assert from "node:assert/strict";
import { test } from "node:test";
import { formatVersion } from "./version";

test("formatVersion shows one clean label when web and API versions match", () => {
  assert.deepEqual(formatVersion("1.0.0", "1.0.0"), {
    label: "v1.0.0",
    title: "WorldFish Digital Brain v1.0.0",
    mismatch: false,
  });
});

test("formatVersion flags when the API reports a different version than the web app", () => {
  assert.deepEqual(formatVersion("1.0.0", "1.1.0"), {
    label: "v1.0.0",
    title: "WorldFish Digital Brain — Web v1.0.0, API v1.1.0",
    mismatch: true,
  });
});

test("formatVersion handles missing API or web versions gracefully", () => {
  assert.deepEqual(formatVersion("1.0.0", undefined), {
    label: "v1.0.0",
    title: "WorldFish Digital Brain v1.0.0",
    mismatch: false,
  });
  assert.deepEqual(formatVersion("", "1.0.0"), {
    label: "v1.0.0",
    title: "WorldFish Digital Brain v1.0.0",
    mismatch: false,
  });
  assert.deepEqual(formatVersion("", null), {
    label: "",
    title: "WorldFish Digital Brain",
    mismatch: false,
  });
});
