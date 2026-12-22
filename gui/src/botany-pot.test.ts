import assert from "node:assert/strict";
import { test } from "node:test";
import { BlockShapes } from "./block-shapes.ts";
import { itemsIn } from "./botany-pot.ts";
import { NO_PACK, type PackIndex } from "./pack-index.ts";
import { CLEAR, OPAQUE, plainBox, type Quad, WHOLE_BLOCK } from "./shape.ts";
import type { Block } from "./world.ts";

const [POT, SOIL, PLANT, WATER] = [1, 2, 3, 4];
const POT_BLOCK = "botanypots:brick_botany_pot";

const INDEX: PackIndex = {
  ...NO_PACK,
  blocks: {
    [POT_BLOCK]: [0, 0],
    "a:shelf": [0, 0],
    "a:dirt": [0, 1],
    "a:rock": [0, 1],
    "a:crop": [0, 2],
  },
  rules: [{ variants: [{ state: "", choices: [{ model: 0 }] }] }],
  models: [
    [0, 0],
    [1, 1],
    [2, 2],
  ],
  shapes: [
    [plainBox([1, 0, 1], [15, 8, 15])],
    [plainBox(...WHOLE_BLOCK)],
    // It stands on the north half of its block.
    [
      {
        ...plainBox([0, 0, 0], [16, 16, 8]),
        faces: [["up", 0, null, true, 0]],
      },
    ],
  ],
  tiles: [
    [POT, 0, 1, OPAQUE],
    [SOIL, 0, 1, OPAQUE],
    [PLANT, 0, 1, OPAQUE],
    [WATER, 0, 1, CLEAR],
  ],
  liquids: { "a:water": { still: 3, flowing: 3, isTinted: false } },
  pots: {
    soils: {
      "a:dirt": { block: "a:dirt", state: {}, onlyTop: true },
      "a:bucket": { block: "a:water", state: {} },
    },
    plants: {
      "a:seed": [{ block: "a:crop", state: {} }],
      "a:reed": [
        { block: "a:crop", state: {}, lift: -0.2 },
        { block: "a:crop", state: {}, scale: [0.5, 1, 0.5], x: 2 },
      ],
    },
  },
  tints: { "a:crop": 0xff0000 },
};
const shapes = new BlockShapes(INDEX);

/** What shows of one picture in a pot in this state. */
function inPot(picture: number, state: Block["state"], name = POT_BLOCK) {
  const { quads } = shapes.at({ name, state }, { x: 0, y: 0, z: 0 });
  return quads.filter(({ tile }) => tile[0] === picture);
}

function reachOf(quads: readonly Quad[], axis: 0 | 1 | 2): number[] {
  const ends = quads.flatMap(({ corners }) => corners.map((c) => c[axis]));
  return [Math.min(...ends), Math.max(...ends)].map(
    (end) => Math.round(end * 1e4) / 1e4,
  );
}

test("a pot is empty where nobody has looked and where nothing is in it", () => {
  const empty: Block["state"][] = [
    {},
    { soil: null, seed: null },
    { soil: null, seed: "a:seed" },
  ];
  for (const state of empty) {
    assert.equal(inPot(POT, state).length, 6);
    assert.equal(inPot(SOIL, state).length + inPot(PLANT, state).length, 0);
  }
  const onlySoil = { soil: "a:dirt", seed: null };
  assert.equal(inPot(SOIL, onlySoil).length, 1);
  assert.equal(inPot(PLANT, onlySoil).length, 0);
});

test("only a pot shows what its state calls soil and seed", () => {
  const state = { soil: "a:dirt", seed: "a:seed" };
  assert.equal(inPot(SOIL, state, "a:shelf").length, 0);
  assert.equal(inPot(PLANT, state, "a:shelf").length, 0);
});

test("a pot says what grows in it, once it has soil", () => {
  const seedIn = (state: Block["state"], name = POT_BLOCK) =>
    itemsIn({ name, state })?.seed;

  assert.equal(seedIn({ soil: "a:dirt", seed: "a:seed" }), "a:seed");
  assert.equal(seedIn({ soil: "a:dirt", seed: null }), undefined);
  assert.equal(seedIn({ soil: null, seed: "a:seed" }), undefined);
  assert.equal(
    seedIn({ soil: "a:dirt", seed: "a:seed" }, "a:shelf"),
    undefined,
  );
});

test("a soil lies 5/8 wide in the pot, and its top 0.398 high", () => {
  const [top, ...others] = inPot(SOIL, { soil: "a:dirt", seed: null });

  assert.deepEqual(others, []);
  assert.equal(top?.direction, "up");
  assert.deepEqual(reachOf([top as Quad], 0), [0.1875, 0.8125]);
  assert.deepEqual(reachOf([top as Quad], 1), [0.3984, 0.3984]);
});

test("a bucket's liquid is a block of its still picture", () => {
  const water = inPot(WATER, { soil: "a:bucket", seed: null });
  assert.equal(water.length, 6);
  assert.deepEqual(reachOf(water, 1), [0, 0.3984]);
});

test("a plant grows from the soil up, in its own color", () => {
  const [top] = inPot(PLANT, { soil: "a:dirt", seed: "a:seed" });

  assert.deepEqual(reachOf([top as Quad], 1), [1.0234, 1.0234]);
  assert.deepEqual(reachOf([top as Quad], 2), [0.1875, 0.5]);
  assert.deepEqual(top?.color, [1, 0, 0]);
});

test("each block of a plant stands on the last, as its recipe turns it", () => {
  const [low, high] = inPot(PLANT, { soil: "a:dirt", seed: "a:reed" });

  assert.deepEqual(reachOf([low as Quad], 1), [0.8984, 0.8984]);
  // Upside down, its top is at its floor, and north is south.
  assert.equal(high?.direction, "down");
  assert.deepEqual(reachOf([high as Quad], 1), [0.8984, 0.8984]);
  assert.deepEqual(reachOf([high as Quad], 2), [0.5, 0.75]);
});

test("a soil turns with its pot, and the plant doesn't", () => {
  const uvOf = (picture: number, facing: string) => {
    const state = { facing, soil: "a:dirt", seed: "a:seed" };
    const [quad] = inPot(picture, state);
    const northWest = quad?.corners.findIndex(([x, , z]) => x < 0.5 && z < 0.5);
    return quad?.uv[northWest ?? -1];
  };

  assert.deepEqual(uvOf(SOIL, "south"), [0, 0]);
  assert.deepEqual(uvOf(SOIL, "north"), [1, 1]);
  assert.deepEqual(uvOf(SOIL, "east"), [1, 0]);
  assert.deepEqual(uvOf(PLANT, "east"), uvOf(PLANT, "south"));
});

test("a plant on what is no soil elsewhere shows that whole block", () => {
  assert.equal(inPot(SOIL, { soil: "a:rock", seed: "a:seed" }).length, 6);
  assert.equal(inPot(SOIL, { soil: "a:rock", seed: null }).length, 0);
});

test("nothing darkens what is in a pot, or hides it", () => {
  const state = { soil: "a:dirt", seed: "a:seed" };
  for (const quad of [...inPot(SOIL, state), ...inPot(PLANT, state)]) {
    assert.equal(quad.isEvenlyLit && quad.staysBright, true);
    assert.equal(quad.hiddenFrom, null);
  }
});
