import assert from "node:assert/strict";
import { test } from "node:test";
import { BlockShapes, Shape } from "./block-shapes.ts";
import type { PackIndex } from "./pack-index.ts";
import {
  type Box,
  CLEAR,
  DIRECTIONS,
  HOLES,
  OPAQUE,
  plainBox,
  quadsOf,
  type Tile,
  WHOLE_BLOCK,
} from "./shape.ts";

const ORIGIN = { x: 0, y: 0, z: 0 };
const CUBE = plainBox(...WHOLE_BLOCK);
const SLAB = plainBox([0, 0, 0], [16, 8, 16]);

const tileOf = (seeThrough: number): Tile => [1, 0, 1, seeThrough];

function shapeOf(box: Box, seeThrough = OPAQUE): Shape {
  return new Shape(quadsOf([box], [tileOf(seeThrough)]));
}

function sideOfShape(shape: Shape, side: string) {
  const quad = shape.quads.find(({ direction }) => direction === side);
  assert.ok(quad);
  return quad;
}

test("only a whole cube that nothing shows through is solid", () => {
  assert.equal(shapeOf(CUBE).isSolid, true);
  assert.equal(shapeOf(CUBE, HOLES).isSolid, false);
  assert.equal(shapeOf(CUBE, CLEAR).isSolid, false);
  assert.equal(shapeOf(SLAB).isSolid, false);
});

test("a slab closes the side it stands on and no other", () => {
  const slab = shapeOf(SLAB);

  assert.deepEqual(
    DIRECTIONS.filter((side) => slab.closes(side)),
    ["down"],
  );
});

test("a block hides only as much of its neighbor as it covers", () => {
  const [cube, slab] = [shapeOf(CUBE), shapeOf(SLAB)];
  const [cubeSide, slabSide] = [
    sideOfShape(cube, "north"),
    sideOfShape(slab, "north"),
  ];

  assert.equal(cube.hides(slabSide, false), true);
  assert.equal(slab.hides(slabSide, false), true);
  assert.equal(slab.hides(cubeSide, false), false);
});

test("glass hides the faces it shares with glass, and nothing else's", () => {
  const glass = shapeOf(CUBE, HOLES);
  const side = sideOfShape(glass, "east");

  assert.equal(glass.hides(side, true), true);
  assert.equal(glass.hides(side, false), false);
});

test("liquids hide the faces between them, though they don't fill the block", () => {
  const water = shapeOf(plainBox([0, 0, 0], [16, 128 / 9, 16]), CLEAR);

  assert.equal(water.hides(sideOfShape(water, "west"), true), true);
});

const INDEX: PackIndex = {
  names: {},
  items: {},
  blockItems: { "a:lamp": [0, 0] },
  upgrades: {},
  blocks: {
    "a:lamp": [0, 0, 1],
    "a:pebble": [1, 0, 1],
    "a:ghost": [1, 2, 2],
    "minecraft:oak_leaves": [1, 3, 3],
  },
  rules: [
    {
      variants: [
        { state: "lit=false", choices: [{ model: 0 }] },
        { state: "lit=true", choices: [{ model: 1 }] },
      ],
    },
    { variants: [{ state: "", choices: [{ model: 0 }, { model: 1 }] }] },
  ],
  models: [
    [0, 0],
    [0, 1],
    [1, 0],
    [2, 0],
  ],
  shapes: [[CUBE], [], [{ ...CUBE, faces: [["up", 0, null, true, 0]] }]],
  tiles: [
    [1, 0, 1, OPAQUE],
    [2, 0, 1, OPAQUE],
  ],
};

test("a block's state picks its picture", () => {
  const shapes = new BlockShapes(INDEX);
  const columnOf = (lit: boolean) =>
    shapes.at({ name: "a:lamp", state: { lit } }, ORIGIN).quads[0]?.tile[0];

  assert.equal(columnOf(false), 1);
  assert.equal(columnOf(true), 2);
});

test("a block that varies by place always looks the same in one place", () => {
  const shapes = new BlockShapes(INDEX);
  const pebble = () => ({ name: "a:pebble", state: {} });
  const places = Array.from({ length: 64 }, (_, x) => ({ x, y: -53, z: 7 }));
  const looks = places.map((place) => shapes.at(pebble(), place));

  assert.equal(new Set(looks).size, 2);
  places.forEach((place, i) => {
    assert.equal(
      new BlockShapes(INDEX).at(pebble(), place).quads[0]?.tile[0],
      looks[i]?.quads[0]?.tile[0],
    );
  });
});

test("a block that nothing can draw is still a cube, in a color of its own", () => {
  const shapes = new BlockShapes(INDEX);
  for (const name of ["a:ghost", "b:unheard_of"]) {
    const shape = shapes.at({ name, state: {} }, ORIGIN);
    assert.equal(shape.isSolid, true);
    assert.notDeepEqual(shape.quads[0]?.color, [1, 1, 1]);
  }
});

test("a gray picture takes the color of its plant", () => {
  const shapes = new BlockShapes(INDEX);
  const leaves = { name: "minecraft:oak_leaves", state: {} };
  const [red = 0, green = 0, blue = 0] =
    shapes.at(leaves, ORIGIN).quads[0]?.color ?? [];

  assert.ok(green > red && green > blue);
});
