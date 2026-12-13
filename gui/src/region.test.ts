import assert from "node:assert/strict";
import { test } from "node:test";
import { boundsOf, isIn, overlapOf, placesIn, type Region } from "./region.ts";
import type { Position } from "./world.ts";

const at = (x: number, y: number, z: number): Position => ({ x, y, z });

test("bounds hold every region", () => {
  const regions: Region[] = [
    { low: at(4, 9, 2), high: at(6, 9, 2) },
    { low: at(5, 3, 1), high: at(5, 4, 8) },
  ];
  assert.deepEqual(boundsOf(regions), { low: at(4, 3, 1), high: at(6, 9, 8) });
  assert.equal(boundsOf([]), undefined);
});

test("what two regions have in common belongs to both", () => {
  const one = { low: at(0, 0, 0), high: at(5, 5, 5) };
  const other = { low: at(4, -2, 5), high: at(9, 1, 8) };
  const both = overlapOf(one, other);
  assert.deepEqual(both, { low: at(4, 0, 5), high: at(5, 1, 5) });
  assert.equal([...placesIn(both)].length, 4);
  assert.ok([...placesIn(both)].every((p) => isIn(one, p) && isIn(other, p)));

  const apart = { low: at(7, 0, 0), high: at(8, 5, 5) };
  assert.deepEqual([...placesIn(overlapOf(one, apart))], []);
});
