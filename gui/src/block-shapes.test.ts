import assert from "node:assert/strict";
import { test } from "node:test";
import { BlockShapes, isFlush, Shape } from "./block-shapes.ts";
import { NO_PACK, type PackIndex } from "./pack-index.ts";
import {
  type Box,
  CLEAR,
  DIRECTIONS,
  type Direction,
  HOLES,
  OPAQUE,
  plainBox,
  quadsOf,
  type Tile,
  WHITE,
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

test("a block hides only the sides it covers of the water it stands in", () => {
  const slab = shapeOf(SLAB);
  const water = shapeOf(CUBE, CLEAR);

  assert.equal(slab.hidesLiquid(sideOfShape(water, "down")), true);
  assert.equal(slab.hidesLiquid(sideOfShape(water, "up")), false);
  assert.equal(slab.hidesLiquid(sideOfShape(water, "north")), false);
});

const INDEX: PackIndex = {
  ...NO_PACK,
  blockItems: { "a:lamp": [0, 0] },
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
    [3, 0, 1, CLEAR],
  ],
  liquids: {
    "minecraft:water": { still: 2, flowing: 2, isTinted: true },
    "a:oil": { still: 2, flowing: 2, isTinted: false },
  },
};

test("a block's state picks its picture", () => {
  const shapes = new BlockShapes(INDEX);
  const columnOf = (lit: boolean) =>
    shapes.at({ name: "a:lamp", state: { lit } }, ORIGIN).quads[0]?.tile[0];

  assert.equal(columnOf(false), 1);
  assert.equal(columnOf(true), 2);
});

test("a lantern that a mod put on a wall looks like the one that hangs", () => {
  const lamp = { ...INDEX.blocks, "a:lantern": INDEX.blocks["a:lamp"] ?? [0] };
  const shapes = new BlockShapes({ ...INDEX, blocks: lamp });
  const pictureOf = (name: string) =>
    shapes.at({ name, state: { lit: true } }, ORIGIN).quads[0]?.tile[0];

  assert.equal(pictureOf("amendments:a/wall_lantern"), pictureOf("a:lantern"));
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

test("a cable reaches toward each block beside it that it joins", () => {
  // Each part is a plate in the plane of one side, or the middle.
  const plates: [Direction, Box][] = [
    ["up", plainBox([6, 16, 6], [10, 16, 10])],
    ["down", plainBox([6, 0, 6], [10, 0, 10])],
    ["north", plainBox([6, 6, 0], [10, 10, 0])],
    ["east", plainBox([16, 6, 6], [16, 10, 10])],
    ["south", plainBox([6, 6, 16], [10, 10, 16])],
    ["west", plainBox([0, 6, 6], [0, 10, 10])],
  ];
  const arms = plates.map(([side], i) => ({
    when: { [`joined_${side}`]: true },
    choices: [{ model: i + 1 }],
  }));
  const middle = [plainBox([6, 6, 6], [10, 10, 10])];
  const network = "a";
  const shapes = new BlockShapes({
    ...NO_PACK,
    joining: {
      "a:cable": { network, hasArms: true },
      "a:importer": { network, hasArms: true },
      "a:lamp": { network },
      "b:cable": { network: "b", hasArms: true },
    },
    blocks: {
      "a:cable": [0, 0, 1, 2, 3, 4, 5, 6],
      "a:importer": [0, 0, 1, 2, 3, 4, 5, 6],
      "a:lamp": [1, 0],
    },
    rules: [
      { parts: [{ choices: [{ model: 0 }] }, ...arms] },
      { variants: [{ state: "", choices: [{ model: 0 }] }] },
    ],
    models: [[0, 0], ...plates.map((_, i) => [i + 1, 0] as const)],
    shapes: [middle, ...plates.map(([, plate]) => [plate])],
    tiles: [WHITE],
  });
  const reachOf = (
    block: { name: string; state: Record<string, string> },
    around: Partial<Record<Direction, typeof block>>,
  ) => {
    const ends = shapes
      .at(block, ORIGIN, (side) => around[side] ?? null)
      .quads.filter(isFlush)
      .map(({ corners }) => corners);
    const isAt = (axis: number, end: number) =>
      ends.some((corners) => corners.every((corner) => corner[axis] === end));
    const isReached: Record<Direction, boolean> = {
      up: isAt(1, 1),
      down: isAt(1, 0),
      north: isAt(2, 0),
      east: isAt(0, 1),
      south: isAt(2, 1),
      west: isAt(0, 0),
    };
    return DIRECTIONS.filter((side) => isReached[side]);
  };
  const cable = { name: "a:cable", state: {} };
  const lamp = { name: "a:lamp", state: { direction: "west" } };
  const pebble = { name: "a:pebble", state: {} };
  const importer = { name: "a:importer", state: { direction: "east" } };
  const foreign = { name: "b:cable", state: {} };

  assert.deepEqual(reachOf(cable, {}), []);
  assert.deepEqual(reachOf(cable, { up: cable, east: lamp, south: pebble }), [
    "up",
    "east",
  ]);
  assert.deepEqual(reachOf(cable, { up: foreign }), []);
  assert.deepEqual(reachOf(cable, { down: cable, west: cable, north: cable }), [
    "down",
    "north",
    "west",
  ]);
  assert.deepEqual(reachOf(lamp, { up: cable }), []);
  // An importer takes items in on its east side, and joins up on the others.
  assert.deepEqual(reachOf(importer, { east: cable, west: cable }), ["west"]);
  assert.deepEqual(reachOf(cable, { west: importer, east: importer }), [
    "east",
  ]);
});

test("a block that the game shows nothing of hides nothing either", () => {
  const shapes = new BlockShapes({
    ...INDEX,
    invisible: ["a:ghost", "a:lamp"],
  });
  const ghost = { name: "a:ghost", state: {} };
  // The game keeps a model for some of them that it never shows.
  const lamp = { name: "a:lamp", state: { lit: false } };

  for (const block of [ghost, lamp]) {
    assert.deepEqual(shapes.at(block, ORIGIN).quads, []);
    assert.equal(shapes.isSolid(block), false);
  }
});

test("a liquid has less of itself the farther it has flowed", () => {
  const shapes = new BlockShapes(INDEX);
  const amountAt = (level?: number) =>
    shapes.liquidIn({
      name: "a:oil",
      state: level === undefined ? {} : { level },
    })?.amount;

  assert.deepEqual([undefined, 0, 1, 7].map(amountAt), [8, 8, 7, 1]);
  assert.deepEqual([8, 15].map(amountAt), [8, 8]);
});

test("a block that stands in water has some in its space", () => {
  const shapes = new BlockShapes(INDEX);
  const liquidIn = (name: string, waterlogged: boolean) =>
    shapes.liquidIn({ name, state: { waterlogged } });

  assert.equal(liquidIn("a:lamp", true)?.name, "minecraft:water");
  assert.equal(liquidIn("a:lamp", true)?.amount, 8);
  assert.equal(liquidIn("a:lamp", false), undefined);
  assert.equal(
    shapes.liquidIn({ name: "minecraft:kelp", state: { age: 3 } })?.name,
    "minecraft:water",
  );
});

test("a liquid hides nothing beside it, and is whole when it's alone", () => {
  const shapes = new BlockShapes(INDEX);
  const water = { name: "minecraft:water", state: { level: 0 } };
  const [, , blue = 0] = shapes.alone(water)[0]?.color ?? [];

  assert.equal(shapes.isSolid(water), false);
  assert.equal(shapes.at(water, ORIGIN).closes("down"), false);
  assert.deepEqual(
    new Set(shapes.alone(water).map(({ direction }) => direction)),
    new Set(DIRECTIONS),
  );
  assert.ok(blue > 0.8);
});
