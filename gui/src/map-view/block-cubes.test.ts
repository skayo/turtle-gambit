import assert from "node:assert/strict";
import { test } from "node:test";
import { WHITE } from "../shape.ts";
import type { Position } from "../world.ts";
import { BlockCubes } from "./block-cubes.ts";

const PLAIN = {
  lookOf: () => ({
    tiles: [WHITE, WHITE, WHITE] as const,
    paleTiles: [WHITE, WHITE, WHITE] as const,
    color: "#ffffff",
    isGround: false,
  }),
};
const FAR_AWAY: Position = { x: 12_000, y: -53, z: -8_000 };

function inARow(length: number): Position[] {
  return Array.from({ length }, (_, i) => ({ ...FAR_AWAY, x: FAR_AWAY.x + i }));
}

function drawnAt(cubes: BlockCubes): Position[] {
  const { geometry, position: origin } = cubes.object;
  const cells = geometry.getAttribute("cell");
  return Array.from({ length: geometry.instanceCount }, (_, i) => ({
    x: cells.getX(i) + origin.x,
    y: cells.getY(i) + origin.y,
    z: cells.getZ(i) + origin.z,
  })).sort((a, b) => a.x - b.x);
}

test("every block drawn is on the map once, past the first buffer too", () => {
  const cubes = new BlockCubes(PLAIN, null);
  const row = inARow(10_000);
  for (const position of [...row, ...row]) cubes.draw(position, "a:block");

  assert.deepEqual(drawnAt(cubes), row);
});

test("erasing a block leaves the others in place", () => {
  const row = inARow(4);
  for (const [i, erased] of row.entries()) {
    const cubes = new BlockCubes(PLAIN, null);
    for (const position of row) cubes.draw(position, "a:block");
    cubes.erase(erased);

    assert.deepEqual(drawnAt(cubes), row.toSpliced(i, 1));
  }
});

test("erasing a block that was never drawn changes nothing", () => {
  const cubes = new BlockCubes(PLAIN, null);
  const [first, second, third] = inARow(3) as [Position, Position, Position];
  cubes.draw(first, "a:block");
  cubes.erase(second);
  cubes.draw(third, "a:block");

  assert.deepEqual(drawnAt(cubes), [first, third]);
});

test("a block keeps its open sides when another is erased", () => {
  const cubes = new BlockCubes(PLAIN, null);
  const [first, second] = inARow(2) as [Position, Position];
  cubes.draw(first, "a:block");
  cubes.draw(second, "a:block");
  cubes.setOpenSides(second, 0b101);
  cubes.erase(first);

  const openSides = cubes.object.geometry.getAttribute("openSides");
  assert.equal(openSides.getX(0), 0b101);
});
