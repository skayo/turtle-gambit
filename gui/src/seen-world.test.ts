import assert from "node:assert/strict";
import { test } from "node:test";
import { SeenWorld } from "./seen-world.ts";
import type { Position } from "./world.ts";

const HERE: Position = { x: 0, y: 0, z: 0 };

const furnace = (state: Record<string, string | boolean>) => ({
  name: "minecraft:furnace",
  state,
});

test("only a change is news", () => {
  const seen = new SeenWorld();

  assert.equal(seen.see(HERE, null), true);
  assert.equal(seen.see(HERE, null), false);
  assert.equal(seen.see(HERE, furnace({})), true);
  assert.equal(seen.see(HERE, furnace({})), false);
  assert.equal(seen.see(HERE, { name: "minecraft:smoker", state: {} }), true);
  assert.equal(seen.see(HERE, null), true);
});

test("a block that changes its state is news", () => {
  const seen = new SeenWorld();
  seen.see(HERE, furnace({ facing: "north", lit: false }));

  assert.equal(seen.see(HERE, furnace({ lit: false, facing: "north" })), false);
  assert.equal(seen.see(HERE, furnace({ facing: "north", lit: true })), true);
  assert.equal(seen.see(HERE, furnace({ facing: "north" })), true);
});
