import assert from "node:assert/strict";
import { test } from "node:test";
import { isPlain, nameFromId } from "./names.ts";

test("an ID reads as a name", () => {
  assert.equal(
    nameFromId("minecraft:deepslate_iron_ore"),
    "Deepslate Iron Ore",
  );
  assert.equal(nameFromId("chipped:stone/cut_stone"), "Stone Cut Stone");
  assert.equal(nameFromId("stone"), "Stone");
});

test("only common ground is plain", () => {
  assert.equal(isPlain("minecraft:deepslate"), true);
  assert.equal(isPlain("minecraft:deepslate_gold_ore"), false);
  assert.equal(isPlain("mod:stone"), false);
});
