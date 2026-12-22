import assert from "node:assert/strict";
import { test } from "node:test";
import { glowOf } from "./glow.ts";
import type { Block } from "./world.ts";

const glow = (name: string, state: Block["state"] = {}) =>
  glowOf({ name, state });

test("a block glows as much as the game says, and most don't at all", () => {
  assert.equal(glow("minecraft:lantern"), 15);
  assert.equal(glow("minecraft:torch"), 14);
  assert.equal(glow("minecraft:magma_block"), 3);
  assert.equal(glow("minecraft:stone"), 0);
});

test("what can be lit glows only while it is", () => {
  for (const name of ["furnace", "redstone_ore", "campfire", "redstone_lamp"]) {
    assert.ok(glow(`minecraft:${name}`, { lit: true }) > 0, name);
    assert.equal(glow(`minecraft:${name}`, { lit: false }), 0, name);
  }
});

test("each candle and each sea pickle adds 3", () => {
  assert.equal(glow("minecraft:red_candle", { lit: true, candles: 4 }), 12);
  assert.equal(glow("minecraft:red_candle", { lit: false, candles: 4 }), 0);
  assert.equal(glow("minecraft:candle_cake", { lit: true }), 3);
  const pickles = { waterlogged: true, pickles: 2 };
  assert.equal(glow("minecraft:sea_pickle", pickles), 9);
  assert.equal(
    glow("minecraft:sea_pickle", { ...pickles, waterlogged: false }),
    0,
  );
});

test("a copper bulb glows less with age", () => {
  const bulbs = ["copper", "exposed_copper", "weathered_copper"];
  const glows = [...bulbs, "waxed_oxidized_copper"].map((name) =>
    glow(`minecraft:${name}_bulb`, { lit: true }),
  );
  assert.deepEqual(glows, [15, 12, 8, 4]);
});

test("a mod's block glows as its state says", () => {
  assert.equal(glow("mod:tank", { light_level: 7 }), 7);
  assert.equal(glow("botanypots:brown_botany_pot", { level: 14 }), 14);
});

test("a mod's lantern or torch glows like the game's own", () => {
  assert.equal(glow("mod:copper_lantern"), 15);
  assert.equal(glow("mod:oak_soul_lantern"), 10);
  assert.equal(glow("mod:stone_wall_torch"), 14);
  assert.equal(glow("mod:copper_lantern", { lit: false }), 0);
  assert.equal(glow("mod:jackolantern"), 0);
});
