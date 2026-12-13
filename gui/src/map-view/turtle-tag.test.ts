import assert from "node:assert/strict";
import { test } from "node:test";
import { edgeToward } from "./turtle-tag.ts";

const WINDOW = { width: 1440, height: 900 };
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
