import assert from "node:assert/strict";
import { test } from "node:test";
import { SeenWorld } from "./seen-world.ts";
import type { Position } from "./world.ts";

const HERE: Position = { x: 0, y: 0, z: 0 };

test("only a change is news", () => {
  const seen = new SeenWorld();

  assert.equal(seen.see(HERE, null), true);
  assert.equal(seen.see(HERE, null), false);
  assert.equal(seen.see(HERE, "minecraft:stone"), true);
  assert.equal(seen.see(HERE, "minecraft:stone"), false);
});
