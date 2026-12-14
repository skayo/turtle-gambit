import assert from "node:assert/strict";
import { test } from "node:test";
import { chunkOf, cornersOf, gridAround } from "./chunk-borders.ts";

test("a place is in the chunk that F3 shows there", () => {
  assert.deepEqual(chunkOf({ x: 0, z: 15 }), { x: 0, z: 0 });
  assert.deepEqual(chunkOf({ x: -1, z: 16 }), { x: -1, z: 1 });
  assert.deepEqual(chunkOf({ x: -32, z: 64 }), { x: -2, z: 4 });
});

test("a chunk's borders go around its 16 by 16 blocks", () => {
  const chunk = { x: -1, z: 2 };

  assert.deepEqual(gridAround(chunk, 0, 63.5), [
    ...[-16.5, 63.5, 31.5, -16.5, 63.5, 47.5],
    ...[-16.5, 63.5, 31.5, -0.5, 63.5, 31.5],
    ...[-0.5, 63.5, 31.5, -0.5, 63.5, 47.5],
    ...[-16.5, 63.5, 47.5, -0.5, 63.5, 47.5],
  ]);
  assert.equal(gridAround(chunk, 3, 63.5).length, 8 * 2 * 6);
  assert.deepEqual(cornersOf(chunk, 40, 88).slice(0, 12), [
    ...[-16.5, 40, 31.5, -16.5, 88, 31.5],
    ...[-16.5, 40, 47.5, -16.5, 88, 47.5],
  ]);
});
