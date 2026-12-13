import assert from "node:assert/strict";
import { test } from "node:test";
import { HELD_MS, HeldSights } from "./held-sights.ts";
import { AHEAD, UP } from "./world.ts";

const { north } = AHEAD;
const STONE = { name: "a:stone", state: {} };
const ORE = { name: "a:ore", state: {} };

test("a turtle that digs and moves on shows one block after another", () => {
  const sights = new HeldSights();

  assert.equal(sights.on(north, STONE, 0), STONE);
  assert.equal(sights.on(north, null, 100), STONE);
  assert.equal(sights.on(north, ORE, 1000), ORE);
  assert.equal(sights.on(north, null, 1100), ORE);
  assert.equal(sights.on(north, undefined, 1500), ORE);
  assert.equal(sights.on(north, STONE, 2000), STONE);
});

test("a block that's gone for good is let go", () => {
  const sights = new HeldSights();
  sights.on(north, STONE, 0);
  sights.on(north, null, 60_000);
  assert.equal(sights.isHolding, true);

  const goneAt = 60_000 + HELD_MS;
  assert.equal(sights.on(north, null, goneAt - 1), STONE);
  assert.equal(sights.on(north, null, goneAt), null);
  assert.equal(sights.isHolding, false);
});

test("open space is held once the turtle hasn't looked", () => {
  const sights = new HeldSights();
  sights.on(north, null, 0);

  assert.equal(sights.on(north, undefined, 100), null);
  assert.equal(sights.on(north, undefined, 100 + HELD_MS), undefined);
});

test("each side is held apart", () => {
  const sights = new HeldSights();
  sights.on(north, STONE, 0);
  sights.on(UP, ORE, 0);

  assert.equal(sights.on(north, null, 100), STONE);
  assert.equal(sights.on(UP, ORE, 100 + HELD_MS), ORE);
  assert.equal(sights.on(north, null, 100 + HELD_MS), null);
});

test("nothing is held once it's forgotten", () => {
  const sights = new HeldSights();
  sights.on(north, STONE, 0);
  sights.forget();

  assert.equal(sights.on(north, null, 100), null);
});
