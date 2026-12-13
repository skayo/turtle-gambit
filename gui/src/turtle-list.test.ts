import assert from "node:assert/strict";
import { test } from "node:test";
import { numberOn } from "./turtle-list.ts";

test("a number key counts by its place, also in the number pad", () => {
  assert.deepEqual(["Digit1", "Digit9", "Numpad4"].map(numberOn), [1, 9, 4]);
});

test("a key without a number leads nowhere", () => {
  const others = ["Digit0", "Numpad0", "KeyF", "F1", "NumpadEnter", ""];
  assert.deepEqual(others.map(numberOn), [0, 0, 0, 0, 0, 0]);
});
