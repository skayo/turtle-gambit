import assert from "node:assert/strict";
import { test } from "node:test";
import { type Joins, joinedUp, type Seamless, WAYS } from "./seamless.ts";
import {
  CLEAR,
  type Direction,
  plainBox,
  type Quad,
  quadsOf,
  type Tile,
  type Turn,
  WHOLE_BLOCK,
} from "./shape.ts";
import type { Block, Position } from "./world.ts";

const picture = (number: number): Tile => [number, 0, 1, CLEAR];
const pictures = (count: number) => [...Array(count).keys()].map(picture);
// What a quarter shows that joins nothing, all, up or down, to a side, or both
// without the corner.
const [ALONE, ALL, UPRIGHT, SIDEWAYS, CORNER] = [0, 1, 2, 3, 4];
const LONE = 99;
const GLASS: Block = { name: "a:glass", state: {} };
const STONE: Block = { name: "a:stone", state: {} };

type Around = Record<string, Block>;

function face(
  side: Direction,
  seamless: Seamless,
  turn?: Turn,
  box = plainBox(...WHOLE_BLOCK),
): Quad {
  const quads = quadsOf([box], [{ tile: picture(LONE), seamless }], turn);
  return quads.find(({ direction }) => direction === side) as Quad;
}

/** A face beside some blocks, each by where it is from the face's own. */
function beside(quad: Quad, around: Around, own = GLASS): readonly Quad[] {
  const blocks = new Map(Object.entries({ "0,0,0": own, ...around }));
  const blockAt = ({ x, y, z }: Position) => blocks.get(`${x},${y},${z}`);
  return joinedUp(quad, blockAt);
}

/** What the quarters show, from the top right one clockwise. */
function quarters(quads: readonly Quad[]): (number | undefined)[] {
  const middles = [
    [0.75, 0.25],
    [0.75, 0.75],
    [0.25, 0.75],
    [0.25, 0.25],
  ] as const;
  const isIn = (at: number, ends: readonly number[]) =>
    at > Math.min(...ends) && at < Math.max(...ends);
  return middles.map(([u, v]) => {
    const quad = quads.find(
      ({ uv }) =>
        isIn(
          u,
          uv.map(([end]) => end),
        ) &&
        isIn(
          v,
          uv.map(([, end]) => end),
        ),
    );
    return quad?.tile[0];
  });
}

const inQuarters = (joins: Joins = "same state"): Seamless => ({
  tiles: pictures(5),
  joins,
});
const RIGHT = { "1,0,0": GLASS };
const ABOVE = { "0,1,0": GLASS };
const BESIDE_ALL = { ...RIGHT, ...ABOVE, "-1,0,0": GLASS, "0,-1,0": GLASS };

test("each quarter of a face shows how its block joins up there", () => {
  const south = face("south", inQuarters());

  assert.deepEqual(quarters(beside(south, {})), [ALONE, ALONE, ALONE, ALONE]);
  assert.deepEqual(quarters(beside(south, RIGHT)), [
    SIDEWAYS,
    SIDEWAYS,
    ALONE,
    ALONE,
  ]);
  assert.deepEqual(quarters(beside(south, ABOVE)), [
    UPRIGHT,
    ALONE,
    ALONE,
    UPRIGHT,
  ]);
  assert.deepEqual(quarters(beside(south, { ...RIGHT, ...ABOVE })), [
    CORNER,
    SIDEWAYS,
    ALONE,
    UPRIGHT,
  ]);
  const corner = { "1,1,0": GLASS };
  assert.equal(
    quarters(beside(south, { ...RIGHT, ...ABOVE, ...corner }))[0],
    ALL,
  );
  assert.deepEqual(quarters(beside(south, corner)), [
    ALONE,
    ALONE,
    ALONE,
    ALONE,
  ]);
});

test("a face is only cut up where its quarters differ, and stays whole", () => {
  const south = face("south", inQuarters());
  const cut = beside(south, { ...RIGHT, ...ABOVE });

  assert.equal(beside(south, {}).length, 1);
  assert.equal(beside(south, BESIDE_ALL).length, 1);
  assert.equal(cut.length, 4);
  for (const { corners, uv } of cut) {
    corners.forEach(([x, y, z], i) => {
      assert.deepEqual([x, 1 - y, z], [...(uv[i] ?? []), 1]);
    });
  }
});

test("a face goes by its picture's own up and right", () => {
  const south = { "0,0,1": GLASS };
  const up = quarters(beside(face("up", inQuarters()), south));
  const down = quarters(beside(face("down", inQuarters()), south));
  const back = quarters(beside(face("north", inQuarters()), RIGHT));
  // A pillar that lies along z has its picture's top in the north.
  const lying = quarters(beside(face("up", inQuarters(), { x: 1 }), south));

  assert.deepEqual(up, [ALONE, UPRIGHT, UPRIGHT, ALONE]);
  assert.deepEqual(down, [UPRIGHT, ALONE, ALONE, UPRIGHT]);
  assert.deepEqual(back, [ALONE, ALONE, SIDEWAYS, SIDEWAYS]);
  assert.deepEqual(lying, [ALONE, UPRIGHT, UPRIGHT, ALONE]);
});

test("half a face shows half of each quarter", () => {
  const slab = plainBox([0, 0, 0], [16, 8, 16]);
  const pieces = beside(face("south", inQuarters(), {}, slab), RIGHT);

  assert.equal(pieces.length, 2);
  assert.deepEqual(quarters(pieces), [undefined, SIDEWAYS, ALONE, undefined]);
});

test("a face can show one picture for the sides it joins, or with corners", () => {
  const bySides = face("south", { tiles: pictures(16), joins: "same state" });
  const byAll = face("south", {
    tiles: pictures(WAYS.length),
    joins: "same state",
  });
  const corner = { ...RIGHT, ...ABOVE, "1,1,0": GLASS };
  const shownBy = (quad: Quad, around: Around) =>
    beside(quad, around).map(({ tile }) => tile[0]);

  assert.equal(WAYS.length, 47);
  assert.deepEqual(shownBy(bySides, {}), [0]);
  assert.deepEqual(shownBy(bySides, corner), [0b0011]);
  assert.deepEqual(shownBy(byAll, { ...RIGHT, ...ABOVE }), [
    WAYS.indexOf(0b0011),
  ]);
  assert.deepEqual(shownBy(byAll, corner), [WAYS.indexOf(0b10011)]);
  assert.deepEqual(shownBy(byAll, { "1,1,0": GLASS }), [WAYS.indexOf(0)]);
});

test("a block joins those that its rule names", () => {
  const isJoined = (joins: Joins, other: Block, own = GLASS, over = {}) => {
    const quad = face("south", inQuarters(joins));
    return (
      quarters(beside(quad, { "1,0,0": other, ...over }, own))[0] === SIDEWAYS
    );
  };
  const lit = { ...GLASS, state: { lit: true } };
  const isTop: Joins = { block: "a:slab", when: { type: "top|double" } };
  const slab = (type: string) => ({ name: "a:slab", state: { type } });

  assert.ok(!isJoined("same state", lit));
  assert.ok(isJoined("same state", lit, lit));
  assert.ok(isJoined({ same: [] }, lit));
  assert.ok(!isJoined({ same: ["lit"] }, lit));
  assert.ok(!isJoined({ same: [] }, STONE));
  assert.ok(isJoined(isTop, slab("double")));
  assert.ok(!isJoined(isTop, slab("bottom")));
  assert.ok(isJoined({ any: [isTop, { block: "a:stone" }] }, STONE));
  assert.ok(isJoined({ not: isTop }, STONE));
  // The second place around a face is to its right.
  assert.ok(isJoined({ every: [{ same: [] }, { toward: 0b10 }] }, GLASS));
  assert.ok(!isJoined({ every: [{ same: [] }, { toward: 0b01 }] }, GLASS));
});

test("some blocks don't join one whose face another of them covers", () => {
  const south = face("south", inQuarters({ uncovered: { same: [] } }));
  const covered = (over: Block) => ({ ...RIGHT, "1,0,1": over });

  assert.equal(quarters(beside(south, covered(STONE)))[0], SIDEWAYS);
  assert.equal(quarters(beside(south, covered(GLASS)))[0], ALONE);
});

test("a face without anything to join stays as it is", () => {
  const [plain] = quadsOf([plainBox(...WHOLE_BLOCK)], [picture(LONE)]);
  assert.ok(plain);
  assert.deepEqual(beside(plain, BESIDE_ALL), [plain]);
});
