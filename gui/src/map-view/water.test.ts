import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import { BlockShapes } from "../block-shapes.ts";
import { NO_PACK } from "../pack-index.ts";
import { SeenWorld, type Sight } from "../seen-world.ts";
import { SEA_LEVEL } from "../world.ts";
import { isInSea, isUnderWater } from "./water.ts";

const still = { still: 0, flowing: 0, isTinted: true };
const shapes = new BlockShapes({
  ...NO_PACK,
  liquids: { "minecraft:water": still, "minecraft:lava": still },
});

function isUnderAt(y: number, name = "minecraft:water", state = {}): boolean {
  const seen = new SeenWorld();
  seen.see({ x: 4, y: 0, z: 7 }, { name, state });
  seen.see({ x: 4, y: 1, z: 7 }, { name, state });
  seen.see({ x: 4, y: 2, z: 7 }, null);
  return isUnderWater(new Vector3(4.3, y, 6.8), seen, shapes);
}

test("an eye is under water up to the water's surface", () => {
  assert.equal(isUnderAt(0), true);
  assert.equal(isUnderAt(0.49), true);
  assert.equal(isUnderAt(1.38), true);
  assert.equal(isUnderAt(1.4), false);
  assert.equal(isUnderAt(2), false);
});

test("an eye among kelp is under water, and one in lava or in the unseen isn't", () => {
  assert.equal(isUnderAt(0, "minecraft:kelp_plant"), true);
  assert.equal(isUnderAt(0, "slab", { waterlogged: true }), true);
  assert.equal(isUnderAt(0, "slab"), false);
  assert.equal(isUnderAt(0, "minecraft:lava"), false);
  assert.equal(isUnderAt(-1), false);
});

test("water is the sea's unless a turtle has seen something else over it", () => {
  const deep = { x: 4, y: SEA_LEVEL - 10, z: 7 };
  const water = { name: "minecraft:water", state: {} };
  const isSeaUnder = (over: Sight, height = SEA_LEVEL - 5) => {
    const seen = new SeenWorld();
    seen.see(deep, water);
    if (over !== undefined) seen.see({ ...deep, y: height }, over);
    return isInSea(deep, seen, shapes);
  };
  assert.equal(isSeaUnder(undefined), true);
  assert.equal(isSeaUnder(water), true);
  assert.equal(isSeaUnder({ name: "minecraft:stone", state: {} }), false);
  assert.equal(isSeaUnder(null), false); // the air of a cave
  assert.equal(isSeaUnder(null, SEA_LEVEL), true);
});
