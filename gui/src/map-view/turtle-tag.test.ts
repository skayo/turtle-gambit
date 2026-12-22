import assert from "node:assert/strict";
import { test } from "node:test";
import { edgeToward, freeTop, outOfCorner } from "./turtle-tag.ts";

const WINDOW = { left: 0, top: 0, right: 1440, bottom: 900 };
const AHEAD = 0.9;
const BEHIND = 1.1;

test("a name waits where the turtle left the view", () => {
  const cases = [
    { at: { x: 2160, y: 450 }, spot: { x: 1440, y: 450, side: "right" } },
    { at: { x: -720, y: 450 }, spot: { x: 0, y: 450, side: "left" } },
    { at: { x: 720, y: -450 }, spot: { x: 720, y: 0, side: "up" } },
    { at: { x: 720, y: 1800 }, spot: { x: 720, y: 900, side: "down" } },
    { at: { x: 2160, y: 0 }, spot: { x: 1440, y: 225, side: "right" } },
  ];
  for (const { at, spot } of cases) {
    assert.deepEqual(edgeToward({ ...at, z: AHEAD }, WINDOW), spot);
  }
});

test("beside a screen on the left, a name waits next to the screen", () => {
  const clear = { left: 600, top: 0, right: 1440, bottom: 900 };

  const under = edgeToward({ x: 300, y: 450, z: AHEAD }, clear);
  assert.deepEqual(under, { x: 600, y: 450, side: "left" });
  const outside = edgeToward({ x: 1860, y: 450, z: AHEAD }, clear);
  assert.deepEqual(outside, { x: 1440, y: 450, side: "right" });
  const behind = edgeToward({ x: 1020, y: 450, z: BEHIND }, clear);
  assert.deepEqual(behind, { x: 1020, y: 900, side: "down" });
});

test("a turtle behind the camera is on the other side", () => {
  const { side } = edgeToward({ x: 900, y: 450, z: BEHIND }, WINDOW);
  assert.equal(side, "left");

  const above = edgeToward({ x: 720, y: 800, z: BEHIND }, WINDOW);
  assert.equal(above.side, "up");
});

test("a turtle straight behind the camera has a side too", () => {
  const spot = edgeToward({ x: 720, y: 450, z: BEHIND }, WINDOW);
  assert.deepEqual(spot, { x: 720, y: 900, side: "down" });
});

const boxAt = (left: number, top: number, width = 100, height = 20) => {
  return { left, top, right: left + width, bottom: top + height };
};

test("a name stays in its place if no other one is there", () => {
  const taken = [boxAt(0, 0), boxAt(300, 100)];
  assert.equal(freeTop(boxAt(100, 100), taken, 0), 100);
});

test("a name goes above the others that are in its place", () => {
  const taken = [boxAt(300, 400), boxAt(340, 372, 100, 20)];

  const top = freeTop(boxAt(320, 405), taken, 0);

  assert.equal(top, 344);
});

test("a name at the top goes below the others instead", () => {
  const taken = [boxAt(300, 8, 100, 40)];
  assert.equal(freeTop(boxAt(320, 8), taken, 8), 56);
});

test("a name whose turtle goes under the list slides along the list's edge", () => {
  const ways: { from: [number, number]; by: [number, number] }[] = [
    { from: [700, 100], by: [-1, 0] },
    { from: [100, 600], by: [0, -1] },
    { from: [650, 550], by: [-1, -1] },
  ];
  for (const { from, by } of ways) {
    let [left, top] = from;
    let before = { left, top };
    while (left > 0 && top > 0) {
      const now = outOfCorner({ left, top }, 420, 430, 1300);
      assert.ok(now.left >= 420 || now.top >= 430, `${now.left} ${now.top}`);
      const moved = Math.hypot(now.left - before.left, now.top - before.top);
      assert.ok(moved < 6, `${moved} px at ${left} ${top}`);
      before = now;
      left += by[0];
      top += by[1];
    }
  }
});

test("where there's no room beside the list, names go under it", () => {
  const spot = outOfCorner({ left: 200, top: 100 }, 270, 290, 250);
  assert.deepEqual(spot, { left: 200, top: 290 });
});
