import assert from "node:assert/strict";
import { test } from "node:test";
import { FROM_ABOVE, fitOf, IN_INVENTORY } from "./small-block.ts";

const spread = (left: number, right: number) => [
  { x: left, y: 0, near: 0 },
  { x: right, y: 0, near: 0 },
];

test("what fits on an icon stays where it is in its block", () => {
  assert.deepEqual(fitOf(spread(-0.2, 0.7), IN_INVENTORY), {
    middle: { x: 0, y: 0 },
    size: 0.625,
  });
});

test("what doesn't fit on an icon fills it from its middle", () => {
  assert.deepEqual(fitOf(spread(-2, 0), IN_INVENTORY), {
    middle: { x: -1, y: 0 },
    size: 0.5,
  });
});

test("a turtle stays in the middle of its icon, whatever it carries", () => {
  assert.deepEqual(fitOf(spread(-0.4, 0.625), FROM_ABOVE), {
    middle: { x: 0, y: 0 },
    size: 0.8,
  });
});
