import assert from "node:assert/strict";
import { test } from "node:test";
import { type AmountAt, type Liquid, liquidFaces } from "./liquids.ts";
import { CLEAR, type Quad, type Tile } from "./shape.ts";
import { AHEAD, type Facing } from "./world.ts";

const STILL: Tile = [1, 0, 1, CLEAR];
const FLOWING: Tile = [2, 0, 2, CLEAR];
const WATER: Liquid = {
  name: "minecraft:water",
  amount: 8,
  still: STILL,
  flowing: FLOWING,
  color: [0, 0, 1],
};
const FACINGS = Object.keys(AHEAD) as Facing[];
const OPEN = 0;

/** Walls everywhere but in the spaces given, such as "1,0,0" for the east. */
function around(spaces: Record<string, number>): AmountAt {
  const amounts: Record<string, number> = { "0,0,0": 8, ...spaces };
  return (x, y, z) => amounts[`${x},${y},${z}`];
}

function beside(facing: Facing, y = 0): string {
  const { x, z } = AHEAD[facing];
  return `${x},${y},${z}`;
}

function faceOf(quads: Quad[], direction: string): Quad {
  return quads.find((quad) => quad.direction === direction) ?? assert.fail();
}

/** How many ninths high a top is at each corner, by where that is. */
function ninths({ corners }: Quad): Record<string, number> {
  return Object.fromEntries(
    corners.map(([x, y, z]) => [
      `${Math.round(x)},${Math.round(z)}`,
      Number((y * 9).toFixed(1)),
    ]),
  );
}

test("a liquid between walls is flat, and as high as there is of it", () => {
  for (const amount of [8, 5, 1]) {
    const top = faceOf(liquidFaces(WATER, around({ "0,0,0": amount })), "up");
    const corners = ["0,0", "0,1", "1,1", "1,0"].map((at) => [at, amount]);

    assert.deepEqual(ninths(top), Object.fromEntries(corners));
    assert.equal(top.tile, STILL);
  }
});

test("a liquid under more of itself fills its space", () => {
  const faces = liquidFaces(WATER, around({ "0,0,0": 3, "0,1,0": 8 }));

  assert.equal(faces.filter(({ direction }) => direction === "up").length, 0);
  assert.deepEqual(
    faceOf(faces, "east").corners.map(([, y]) => y),
    [1, 0, 0, 1],
  );
});

test("a liquid leans down toward open space and up toward a falling one", () => {
  const spaces = around({ "1,0,0": OPEN, "-1,0,0": 8, "-1,1,0": 8 });
  const top = faceOf(liquidFaces(WATER, spaces), "up");

  // The game counts a full corner ten times: (8 * 10 + 0) / 11 is 7.3 ninths.
  assert.deepEqual(ninths(top), { "0,0": 9, "0,1": 9, "1,0": 7.3, "1,1": 7.3 });
});

test("liquids beside each other are as high where they meet", () => {
  const pond: Record<string, number> = {
    "0,0,0": 8,
    "1,0,0": 6,
    "0,0,1": 7,
    "1,0,1": 5,
    "1,0,-1": OPEN,
    "0,0,-1": 3,
    "2,0,0": OPEN,
    "2,0,1": 4,
  };
  const from = (x: number): AmountAt => {
    return (dx, y, z) => pond[`${x + dx},${y},${z}`];
  };
  const west = ninths(faceOf(liquidFaces(WATER, from(0)), "up"));
  const east = ninths(faceOf(liquidFaces(WATER, from(1)), "up"));

  assert.equal(west["1,0"], east["0,0"]);
  assert.equal(west["1,1"], east["0,1"]);
});

test("the flowing picture runs the way the liquid does", () => {
  for (const facing of FACINGS) {
    const { x, z } = AHEAD[facing];
    for (const spaces of [
      { [beside(facing)]: 5 },
      { [beside(facing)]: OPEN, [beside(facing, -1)]: 8 },
    ]) {
      const top = faceOf(liquidFaces(WATER, around(spaces)), "up");
      const down = top.corners.map(([cornerX, , cornerZ], i) => {
        const isDownstream = (cornerX - 0.5) * x + (cornerZ - 0.5) * z > 0;
        return { isDownstream, v: top.uv[i]?.[1] ?? 0 };
      });

      assert.equal(top.tile, FLOWING);
      for (const { isDownstream, v } of down) {
        assert.equal(v.toFixed(2), isDownstream ? "0.75" : "0.25");
      }
    }
  }
});

test("a liquid that flows every way at once lies still", () => {
  const spaces = FACINGS.map((facing) => [beside(facing), 7]);
  const top = faceOf(
    liquidFaces(WATER, around(Object.fromEntries(spaces))),
    "up",
  );

  assert.equal(top.tile, STILL);
});

test("a liquid has no faces where it meets more of itself", () => {
  const faces = liquidFaces(WATER, around({ "1,0,0": 2, "0,-1,0": 8 }));
  const directions = new Set(faces.map(({ direction }) => direction));

  assert.deepEqual([...directions].sort(), ["north", "south", "up", "west"]);
});

test("the surface shows from inside the liquid, and its bottom doesn't", () => {
  const faces = liquidFaces(WATER, around({ "1,0,0": OPEN }));
  const count = (direction: string) =>
    faces.filter((face) => face.direction === direction).length;
  const [outside, inside] = faces.filter(({ direction }) => direction === "up");

  assert.deepEqual([count("up"), count("east"), count("down")], [2, 2, 1]);
  assert.deepEqual(inside?.corners, outside?.corners.toReversed());
});

test("a top that reaches the next block is hidden by it, and no other is", () => {
  const full = { "1,0,0": 8, "1,1,0": 8, "-1,0,0": 8, "-1,1,0": 8 };
  const hiddenFrom = (spaces: Record<string, number>) =>
    faceOf(liquidFaces(WATER, around(spaces)), "up").hiddenFrom;

  assert.equal(hiddenFrom(full), "up");
  assert.equal(hiddenFrom({}), null);
});
