import assert from "node:assert/strict";
import { test } from "node:test";
import {
  type Box,
  DIRECTIONS,
  type Direction,
  opposite,
  type Patch,
  type Point,
  plainBox,
  type Quad,
  quadsOf,
  sideOf,
  type Turn,
  WHITE,
  WHOLE_BLOCK,
} from "./shape.ts";

const CUBE = plainBox(...WHOLE_BLOCK);

function faceOf(box: Box, from: Direction, turn?: Turn): Quad {
  const only = { ...box, faces: box.faces.filter(([side]) => side === from) };
  const [quad] = quadsOf([only], [WHITE], turn);
  assert.ok(quad);
  return quad;
}

/** The middle of a face, from the middle of the block. */
function middleOf({ corners }: Quad): number[] {
  return [0, 1, 2].map((axis) => {
    const sum = corners.reduce(
      (total, corner) => total + (corner[axis] ?? 0),
      0,
    );
    return Math.round((sum / 4 - 0.5) * 1000) / 1000 + 0;
  });
}

test("every face of a cube lies on the side it faces", () => {
  for (const side of DIRECTIONS) {
    const { x, y, z } = sideOf(side);
    assert.deepEqual(
      middleOf(faceOf(CUBE, side)),
      [x, y, z].map((end) => end / 2),
    );
  }
});

test("a face takes the block's color, one of its own, or none", () => {
  const tinted = (tint: boolean | number) =>
    quadsOf(
      [{ ...CUBE, faces: [["up", 0, null, tint, 0]] }],
      [WHITE],
      {},
      [0, 1, 0],
    )[0]?.color;

  assert.deepEqual(tinted(true), [0, 1, 0]);
  assert.deepEqual(tinted(false), [1, 1, 1]);
  assert.deepEqual(tinted(0xff0033), [1, 0, 0.2]);
});

test("a piece of a 3D model turns with its block, and knows the side it's in", () => {
  const roof: Patch = {
    corners: [
      [0, 1, 0],
      [0, 1, 1],
      [1, 1, 1],
    ],
    uv: [
      [0, 0],
      [0, 1],
      [1, 1],
    ],
    tile: 0,
    tint: false,
  };
  const lower: Patch = {
    ...roof,
    corners: roof.corners.map(([x, y, z]) => [x, y / 2, z]),
  };
  const [quad] = quadsOf([roof], [WHITE]);
  const [turned] = quadsOf([roof], [WHITE], { x: 1 });
  const [inside] = quadsOf([lower], [WHITE]);

  assert.deepEqual([quad?.direction, quad?.hiddenFrom], ["up", "up"]);
  assert.deepEqual([turned?.direction, turned?.hiddenFrom], ["north", "north"]);
  assert.deepEqual([inside?.direction, inside?.hiddenFrom], ["up", null]);
  // It has three corners, and everything that draws a face goes by four.
  assert.deepEqual(quad?.corners[3], quad?.corners[2]);
  assert.deepEqual(quad?.uv[3], quad?.uv[2]);
});

test("a state turns a block the way the game does", () => {
  const turns: [Direction, Turn, Direction][] = [
    ["north", { y: 1 }, "east"],
    ["north", { y: 2 }, "south"],
    ["north", { y: 3 }, "west"],
    ["up", { x: 1 }, "north"],
    ["up", { x: 2 }, "down"],
    ["up", { x: 1, y: 1 }, "east"],
    ["up", { y: 1 }, "up"],
  ];
  for (const [from, turn, to] of turns) {
    const quad = faceOf(CUBE, from, turn);
    const { x, y, z } = sideOf(to);
    assert.equal(quad.direction, to);
    assert.equal(quad.hiddenFrom, to);
    assert.deepEqual(
      middleOf(quad),
      [x, y, z].map((end) => end / 2),
    );
  }
});

test("a face without its own piece shows the part of the picture it covers", () => {
  const peg = plainBox([4, 0, 4], [12, 8, 12]);

  assert.deepEqual(faceOf(peg, "north").uv, [
    [0.25, 0.5],
    [0.25, 1],
    [0.75, 1],
    [0.75, 0.5],
  ]);
});

test("a turned picture starts at its next corner", () => {
  const upright: Box = { ...CUBE, faces: [["north", 0, null, false, 0]] };
  const turned: Box = { ...CUBE, faces: [["north", 0, null, false, 1]] };
  const { uv } = faceOf(upright, "north");

  assert.deepEqual(faceOf(turned, "north").uv, [...uv.slice(1), uv[0]]);
});

test("a picture kept upright lies as it would on a block that isn't turned", () => {
  // Where each corner is tells what it shows, whichever way the block is turned.
  const shownAt = (box: Box, turn: Turn) =>
    new Map(
      quadsOf([box], [WHITE], turn).flatMap(({ direction, corners, uv }) =>
        corners.map((corner, i) => [
          [direction, ...corner.map((end) => Math.round(end * 16))].join(),
          uv[i]?.map((end) => Math.round(end * 16) + 0).join(),
        ]),
      ),
    );
  const still = shownAt(CUBE, {});
  for (const y of [1, 2, 3]) {
    const upright = shownAt(CUBE, { y, keepsPictureUpright: true });
    assert.deepEqual(new Map([...upright].sort()), new Map([...still].sort()));
  }
  const tipped = shownAt(CUBE, { y: 1 });
  assert.notDeepEqual(new Map([...tipped].sort()), new Map([...still].sort()));
});

test("a tilted box swings around its own point, and can stretch to fit", () => {
  const plank: Box = {
    from: [0, 8, 0],
    to: [16, 8, 16],
    faces: [["up", 0, null, false, 0]],
    tilt: { origin: [8, 8, 8], axis: "z", angle: 45 },
  };
  const highest = (box: Box) =>
    Math.max(...faceOf(box, "up").corners.map(([, y]) => y));
  const stretched: Box = {
    ...plank,
    tilt: { origin: [8, 8, 8], axis: "z", angle: 45, stretch: true },
  };

  assert.ok(Math.abs(highest(plank) - (0.5 + Math.SQRT1_2 / 2)) < 1e-9);
  assert.ok(Math.abs(highest(stretched) - 1) < 1e-9);
});

test("a quarter's tilt takes each side to the next, as in the game", () => {
  const up: Point = [8, 16, 8];
  const south: Point = [8, 8, 16];
  const east: Point = [16, 8, 8];
  const tilted = (axis: "x" | "y" | "z", end: Point) => {
    const stick: Box = {
      from: end,
      to: end,
      faces: [["up", 0, null, false, 0]],
      tilt: { origin: [8, 8, 8], axis, angle: 90 },
    };
    return middleOf(faceOf(stick, "up"));
  };

  assert.deepEqual(tilted("x", up), [0, 0, 0.5]);
  assert.deepEqual(tilted("x", south), [0, -0.5, 0]);
  assert.deepEqual(tilted("y", south), [0.5, 0, 0]);
  assert.deepEqual(tilted("y", east), [0, 0, -0.5]);
  assert.deepEqual(tilted("z", east), [0, 0.5, 0]);
  assert.deepEqual(tilted("z", up), [-0.5, 0, 0]);
});

test("only a face on the block's side is hidden by what touches it", () => {
  const slab = plainBox([0, 0, 0], [16, 8, 16]);

  assert.equal(faceOf(slab, "down").hiddenFrom, "down");
  assert.equal(faceOf(slab, "north").hiddenFrom, "north");
  assert.equal(faceOf(slab, "up").hiddenFrom, null);
});

test("every side has an opposite", () => {
  for (const side of DIRECTIONS) {
    const [here, there] = [sideOf(side), sideOf(opposite(side))];
    assert.equal(here.x + there.x, 0);
    assert.equal(here.y + there.y, 0);
    assert.equal(here.z + there.z, 0);
  }
});
