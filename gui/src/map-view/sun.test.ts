import assert from "node:assert/strict";
import { test } from "node:test";
import { TOWARD_SUN } from "./sun.ts";

// The game colors the horizon while the height of the sun is under this.
const SUNSET_UNDER = 0.4;

test("the sun is low enough to be seen and too high for a sunset", () => {
  assert.ok(Math.abs(TOWARD_SUN.length() - 1) < 1e-9);
  assert.ok(TOWARD_SUN.y > SUNSET_UNDER);
  assert.ok(TOWARD_SUN.y < 0.5);
});
