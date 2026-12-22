import assert from "node:assert/strict";
import { test } from "node:test";
import { Box3, Vector3 } from "three";
import { Clouds, cloudFaces } from "./clouds.ts";
import { ORDER } from "./draw-order.ts";

const ROWS = ["##  ", "    ", "    ", "    "];
const BLOCKS_A_SECOND = 0.6;
const DECK = new Vector3(0, 66, 0);
const OVER_THEM = new Vector3(0, 250, 0);
const MAP = new Box3(new Vector3(-50, 0, -50), new Vector3(50, 70, 50));

/** The shade of each face, from the darkest. */
function shades(rows: readonly string[]): number[] {
  return cloudFaces(rows)
    .shade.filter((_, i) => i % 4 === 0)
    .toSorted((a, b) => a - b);
}

/** How far some clouds drift between the first of these moments and the last. */
function driftOver(moments: readonly number[]): number {
  const clouds = new Clouds(ROWS);
  const start = clouds.drifted;
  for (const now of moments) clouds.surround(DECK, now, 1, MAP);
  return clouds.drifted - start;
}

function isNear(actual: number, expected: number): void {
  assert.ok(Math.abs(actual - expected) < 1e-9, `${actual}, not ${expected}`);
}

test("a cloud is as bright on each side as in the game", () => {
  const alone = ["#  ", "   ", "   "];
  assert.deepEqual(shades(alone), [0.7, 0.8, 0.8, 0.9, 0.9, 1]);
});

test("two pieces of a cloud that touch have no side between them", () => {
  const eastAndWest = [0.9, 0.9];
  const twoPieces = [0.7, 0.7, 0.8, 0.8, 0.8, 0.8, ...eastAndWest, 1, 1];
  assert.deepEqual(shades(ROWS), twoPieces);
  assert.deepEqual(shades(["#  #", "    ", "    "]), twoPieces, "at the ends");
  const northAndSouth = [0.8, 0.8];
  assert.deepEqual(shades(["#  ", "   ", "   ", "#  "]), [
    0.7,
    0.7,
    ...northAndSouth,
    0.9,
    0.9,
    0.9,
    0.9,
    1,
    1,
  ]);
});

test("clouds drift west as fast as in the game while the map draws", () => {
  const everyFrame = Array.from({ length: 101 }, (_, i) => 5000 + i * 20);
  isNear(driftOver(everyFrame), 2 * BLOCKS_A_SECOND);
});

test("after a pause clouds go on from where they were", () => {
  isNear(driftOver([5000]), 0);
  isNear(driftOver([5000, 65_000]), 0.1 * BLOCKS_A_SECOND);
});

test("clouds stand still while the moment stays the same or goes back", () => {
  isNear(driftOver([0, 0, 0]), 0);
  isNear(driftOver([5000, 0]), 0);
});

test("clouds are drawn before water from below, and last from above", () => {
  const clouds = new Clouds(ROWS);
  const ordersFor = (eye: Vector3) => {
    clouds.surround(eye, 0, 1, MAP);
    return clouds.object.children.map(({ renderOrder }) => renderOrder);
  };
  const [below, above] = [ordersFor(DECK), ordersFor(OVER_THEM)];
  assert.ok(Math.max(...below) < ORDER.clearBlocks);
  assert.ok(Math.min(...above) > ORDER.turtles + 5);
  for (const [nearest = 0, shown = 0] of [below, above]) {
    assert.ok(nearest < shown, "how near they are comes first");
  }
});

test("clouds are gone where there's no daylight", () => {
  const clouds = new Clouds(ROWS);
  clouds.surround(DECK, 0, 0, MAP);
  assert.equal(clouds.object.visible, false);
  clouds.surround(DECK, 0, 0.5, MAP);
  assert.equal(clouds.object.visible, true);
});
