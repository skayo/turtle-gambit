import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import { cellsAlong } from "./ray.ts";

test("a ray along an axis passes through the cells on it", () => {
  const cells = cellsAlong(new Vector3(0.2, 5, -3), new Vector3(0, -1, 0), 2);

  assert.deepEqual(
    [...cells],
    [
      { x: 0, y: 5, z: -3 },
      { x: 0, y: 4, z: -3 },
      { x: 0, y: 3, z: -3 },
    ],
  );
});

test("a ray never skips a cell, whichever way it goes", () => {
  for (const toward of [
    new Vector3(1, 2, 3),
    new Vector3(-3, 1, -2),
    new Vector3(5, -0.1, 0),
  ]) {
    const from = new Vector3(-812.4, 63.9, 1200.49);
    const cells = [...cellsAlong(from, toward.normalize(), 40)];
    cells.slice(1).forEach((cell, i) => {
      const last = cells[i] ?? cell;
      const steps =
        Math.abs(cell.x - last.x) +
        Math.abs(cell.y - last.y) +
        Math.abs(cell.z - last.z);
      assert.equal(steps, 1);
    });

    const end = from.addScaledVector(toward, 40).round();
    assert.deepEqual(cells.at(-1), { x: end.x, y: end.y, z: end.z });
  }
});
