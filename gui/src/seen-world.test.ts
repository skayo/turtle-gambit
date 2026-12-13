import assert from "node:assert/strict";
import { test } from "node:test";
import { SeenWorld } from "./seen-world.ts";
import { DOWN, type Position, SIDES, UP } from "./world.ts";

const HERE: Position = { x: 0, y: 0, z: 0 };

function openSidesOf(seen: SeenWorld, position: Position): Position[] {
  const sides = seen.openSides(position);
  return SIDES.filter((_, i) => (sides >> i) & 1);
}

test("a block is open only where the turtles have seen open space", () => {
  const seen = new SeenWorld();
  seen.see(HERE, "minecraft:stone");
  seen.see(UP, null);
  seen.see(DOWN, "minecraft:stone");

  assert.deepEqual(openSidesOf(seen, HERE), [UP]);
});

test("a wall between two tunnels is open on both sides", () => {
  const seen = new SeenWorld();
  seen.see(UP, null);
  seen.see(DOWN, null);

  assert.deepEqual(openSidesOf(seen, HERE), [UP, DOWN]);
});

test("a side closes again when a block fills it", () => {
  const seen = new SeenWorld();
  seen.see(UP, null);
  seen.see(UP, "minecraft:stone");

  assert.deepEqual(openSidesOf(seen, HERE), []);
});

test("only a change is news", () => {
  const seen = new SeenWorld();

  assert.equal(seen.see(HERE, null), true);
  assert.equal(seen.see(HERE, null), false);
  assert.equal(seen.see(HERE, "minecraft:stone"), true);
  assert.equal(seen.see(HERE, "minecraft:stone"), false);
});
