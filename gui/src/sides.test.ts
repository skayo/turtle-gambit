import assert from "node:assert/strict";
import { test } from "node:test";
import { around, findsAmong } from "./sides.ts";

const ROCK = { name: "minecraft:deepslate", state: {} };
const ORE = { name: "minecraft:deepslate_gold_ore", state: {} };
const CHEST = { name: "minecraft:chest", state: { facing: "north" } };

test("a turtle's sides turn with it", () => {
  const sideToTheWest = (facing: "north" | "south") =>
    around({ facing }).find(([, { x }]) => x === -1)?.[0];

  assert.equal(sideToTheWest("north"), "Left");
  assert.equal(sideToTheWest("south"), "Right");
});

test("only what isn't plain rock is a find, and each kind once", () => {
  const sights = [ORE, ROCK, null, undefined, CHEST, ORE];
  const sides = around({ facing: "north" }).map(([name], i) => {
    return { name, sight: sights[i] };
  });

  assert.deepEqual(findsAmong(sides), [ORE.name, CHEST.name]);
  assert.deepEqual(findsAmong([{ name: "Ahead", sight: ROCK }]), []);
});
