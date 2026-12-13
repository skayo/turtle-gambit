import assert from "node:assert/strict";
import { test } from "node:test";
import { nameFromId } from "./names.ts";

test("an ID reads as a name", () => {
  assert.equal(
    nameFromId("minecraft:deepslate_iron_ore"),
    "Deepslate Iron Ore",
  );
  assert.equal(nameFromId("chipped:stone/cut_stone"), "Stone Cut Stone");
  assert.equal(nameFromId("stone"), "Stone");
});
