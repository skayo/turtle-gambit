import assert from "node:assert/strict";
import { test } from "node:test";
import { choicesFor, pickAt, type Rules } from "./block-rules.ts";

const FURNACE: Rules = {
  variants: [
    { state: "facing=east,lit=false", choices: [{ model: 0, y: 1 }] },
    { state: "facing=east,lit=true", choices: [{ model: 1, y: 1 }] },
    { state: "facing=north,lit=false", choices: [{ model: 0 }] },
  ],
};
const FENCE: Rules = {
  parts: [
    { choices: [{ model: 0 }] },
    { when: { north: "true" }, choices: [{ model: 1 }] },
    { when: { east: "low|tall" }, choices: [{ model: 2 }] },
    { when: { OR: [{ south: true }, { west: "1" }] }, choices: [{ model: 3 }] },
    { when: { AND: [{ south: true }, { west: 1 }] }, choices: [{ model: 4 }] },
  ],
};

const modelsFor = (
  rules: Rules,
  state: Record<string, string | boolean | number>,
) => choicesFor(rules, state).map(([choice]) => choice?.model);

test("a variant fits when the block has all of its properties", () => {
  const lit = { facing: "east", lit: true, waterlogged: false };

  assert.deepEqual(choicesFor(FURNACE, lit), [[{ model: 1, y: 1 }]]);
});

test("a block is every part whose condition holds", () => {
  assert.deepEqual(modelsFor(FENCE, { north: false, east: "none" }), [0]);
  assert.deepEqual(modelsFor(FENCE, { north: true, east: "tall" }), [0, 1, 2]);
  assert.deepEqual(modelsFor(FENCE, { south: true, west: 0 }), [0, 3]);
  assert.deepEqual(modelsFor(FENCE, { south: true, west: 1 }), [0, 3, 4]);
});

test("a block whose state isn't known is drawn in its first way", () => {
  const wire: Rules = {
    parts: [{ when: { east: "side" }, choices: [{ model: 7 }] }],
  };

  assert.deepEqual(modelsFor(FURNACE, {}), [0]);
  assert.deepEqual(modelsFor(wire, {}), [7]);
  assert.deepEqual(modelsFor({ variants: [] }, {}), []);
});

test("a heavier choice is picked more often", () => {
  const choices = [{ model: 0, weight: 3 }, { model: 1 }];
  const picked = [0, 0.5, 0.74, 0.76, 0.999].map(
    (chance) => pickAt(choices, chance).model,
  );

  assert.deepEqual(picked, [0, 0, 0, 1, 1]);
});
