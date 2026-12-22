import assert from "node:assert/strict";
import { test } from "node:test";
import { type Area, BaseEdge, fenceAround } from "./base-edge.ts";

const AREA: Area = [-40, 8, -8, 27];

test("the fence stands on the outer sides of the area's blocks", () => {
  const ends = fenceAround(AREA, [-8, 0]);
  const [xs, ys, zs] = [0, 1, 2].map((axis) =>
    ends.filter((_, i) => i % 3 === axis),
  );

  assert.deepEqual(new Set(ys), new Set([-8, 0]));
  assert.deepEqual(new Set(xs), new Set([-40.5, -24.5, -8.5, -7.5]));
  assert.deepEqual(new Set(zs), new Set([7.5, 23.5, 27.5]));
  // Two rails of 4 lines, and posts at 4 places on the long sides and 1 between.
  assert.equal(ends.length / 6, 2 * 4 + 2 * 4 + 2 * 1);
});

test("without an area there's nothing to show", () => {
  const edge = new BaseEdge();
  edge.toggle();
  assert.equal(edge.isShown, false);

  edge.goAround(AREA);
  assert.equal(edge.isShown, false);
  edge.toggle();
  assert.equal(edge.isShown, true);

  edge.goAround(undefined);
  assert.equal(edge.isShown, false);
});
