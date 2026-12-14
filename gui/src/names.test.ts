import assert from "node:assert/strict";
import { test } from "node:test";
import { isPlain, nameFromId, offTheWall, withNames } from "./names.ts";

test("an ID reads as a name", () => {
  assert.equal(
    nameFromId("minecraft:deepslate_iron_ore"),
    "Deepslate Iron Ore",
  );
  assert.equal(nameFromId("chipped:stone/cut_stone"), "Stone Cut Stone");
  assert.equal(nameFromId("stone"), "Stone");
});

test("what is on a wall has another name elsewhere", () => {
  const names = {
    "amendments:wall_lantern": "minecraft:lantern",
    "amendments:a_mod/wall_copper_lantern": "a_mod:copper_lantern",
    "minecraft:oak_wall_sign": "minecraft:oak_sign",
    "minecraft:stone_brick_wall": "minecraft:stone_brick_wall",
    "another_mod:wall_lantern": "another_mod:wall_lantern",
  };
  for (const [onAWall, elsewhere] of Object.entries(names)) {
    assert.equal(offTheWall(onAWall), elsewhere);
  }
});

test("only common ground is plain", () => {
  assert.equal(isPlain("minecraft:deepslate"), true);
  assert.equal(isPlain("minecraft:deepslate_gold_ore"), false);
  assert.equal(isPlain("mod:stone"), false);
});

test("a text gets names in place of its IDs, and nothing else", () => {
  const why = "failed: the storage lacks 8 minecraft:raw_iron, 2 ae2:silicon";
  assert.equal(
    withNames(why),
    "failed: the storage lacks 8 Raw Iron, 2 Silicon",
  );
  const own = withNames(why, (id) =>
    id === "ae2:silicon" ? "AE2 Silicon" : id,
  );
  assert.match(own, /lacks 8 minecraft:raw_iron, 2 AE2 Silicon$/);
});
