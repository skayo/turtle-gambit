import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import { BlockShapes } from "../block-shapes.ts";
import { NO_PACK } from "../pack-index.ts";
import { SeenWorld } from "../seen-world.ts";
import { isUnderWater } from "./water.ts";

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
