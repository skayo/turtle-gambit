import assert from "node:assert/strict";
import { test } from "node:test";
import { SeenWorld } from "../seen-world.ts";
import { WHITE } from "../shape.ts";
import { DOWN, type Position, plus, SIDES, UP } from "../world.ts";
import { FaceBuilder } from "./faces.ts";

const HERE: Position = { x: 0, y: 0, z: 0 };
const PLAIN = {
  lookOf: () => ({
    tiles: [WHITE, WHITE, WHITE] as const,
    paleTiles: [WHITE, WHITE, WHITE] as const,
    color: "#ffffff",
    isGround: true,
  }),
};

function worldOf(cells: [Position, string | null][]): SeenWorld {
  const seen = new SeenWorld();
  for (const [position, block] of cells) seen.see(position, block);
  return seen;
}

function facesIn(seen: SeenWorld, cells: Position[]) {
  return new FaceBuilder(seen, PLAIN).facesOf(cells, HERE);
}

/** How many faces a list of triangles draws. */
const count = (triangles: number[]) => triangles.length / 6;

function brightnessOf(seen: SeenWorld, cell: Position): number[] {
  const { color, blocks } = facesIn(seen, [cell]);
  assert.equal(count(blocks), 1);
  return [0, 1, 2, 3].map((corner) => Number(color[corner * 3]?.toFixed(2)));
}

/** A floor of rock with open space over it, as wide as given. */
function floor(width: number): SeenWorld {
  const cells: [Position, string | null][] = [];
  for (let x = -5; x <= 5; x++) {
    for (let z = -width; z <= width; z++) {
      cells.push([{ x, y: 0, z }, null], [{ x, y: -1, z }, "stone"]);
    }
  }
  return worldOf(cells);
}

test("a block shows only the sides that face open space", () => {
  const seen = worldOf([
    [HERE, "stone"],
    [UP, null],
    [DOWN, "stone"],
  ]);
  const { blocks, unseen } = facesIn(seen, [HERE]);

  assert.equal(count(blocks), 1);
  assert.equal(count(unseen), 0);
});

test("open space has a wall wherever no turtle has looked", () => {
  const seen = worldOf([
    [HERE, null],
    [UP, null],
    [DOWN, "stone"],
  ]);
  const { blocks, unseen } = facesIn(seen, [HERE]);

  assert.equal(count(blocks), 0);
  assert.equal(count(unseen), 4);
});

test("a block's face turns toward the open space it borders", () => {
  for (const side of SIDES) {
    const seen = worldOf([
      [HERE, "stone"],
      [side, null],
    ]);
    const { position, blocks } = facesIn(seen, [HERE]);

    assert.deepEqual(facingOf(blocks, position), plus(side, HERE));
  }
});

test("a wall nobody has looked at turns toward the open space it borders", () => {
  for (const side of SIDES) {
    const others = SIDES.filter((other) => other !== side);
    const seen = worldOf([
      [HERE, null],
      ...others.map((other): [Position, string] => [other, "stone"]),
    ]);
    const { position, unseen } = facesIn(seen, [HERE]);

    assert.equal(count(unseen), 1);
    assert.deepEqual(facingOf(unseen, position), plus(minus(HERE, side), HERE));
  }
});

test("a floor is darker between walls than out in the open", () => {
  const onFloor = { x: 0, y: -1, z: 0 };

  assert.deepEqual(brightnessOf(floor(3), onFloor), [1, 1, 1, 1]);
  assert.deepEqual(brightnessOf(floor(0), onFloor), [0.6, 0.6, 0.6, 0.6]);
});

/** The way the first of some triangles faces. */
function facingOf(triangles: number[], position: number[]): Position {
  const [a, b, c] = triangles.slice(0, 3).map((corner) => {
    const [x = 0, y = 0, z = 0] = position.slice(corner * 3);
    return { x, y, z };
  }) as [Position, Position, Position];
  const [u, v] = [minus(b, a), minus(c, a)];
  return {
    x: u.y * v.z - u.z * v.y + 0,
    y: u.z * v.x - u.x * v.z + 0,
    z: u.x * v.y - u.y * v.x + 0,
  };
}

function minus(a: Position, b: Position): Position {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
}
