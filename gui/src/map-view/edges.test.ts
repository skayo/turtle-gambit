import assert from "node:assert/strict";
import { test } from "node:test";
import type { Region } from "../region.ts";
import { edgesOf } from "./edges.ts";

const region = (low: number[], high: number[]): Region => {
  const [a = 0, b = 0, c = 0] = low;
  const [d = 0, e = 0, f = 0] = high;
  return { low: { x: a, y: b, z: c }, high: { x: d, y: e, z: f } };
};

/** Each edge as text, from its lower end. */
function edges(...regions: Region[]): string[] {
  const numbers = edgesOf(regions);
  return Array.from({ length: numbers.length / 6 }, (_, i) =>
    numbers.slice(i * 6, i * 6 + 6).join(" "),
  );
}

test("a region has the twelve edges of a box around its blocks", () => {
  const found = edges(region([2, 5, -3], [4, 5, 0]));
  assert.equal(found.length, 12);
  assert.ok(found.includes("1.5 4.5 -3.5 4.5 4.5 -3.5"));
  assert.ok(found.includes("4.5 5.5 -3.5 4.5 5.5 0.5"));
});

test("regions that touch have no edge between them", () => {
  const levels = [1, 4, 7].map((y) => region([0, y, 0], [9, y + 2, 9]));
  const whole = region([0, 1, 0], [9, 9, 9]);
  assert.deepEqual(edges(...levels).sort(), edges(whole).sort());

  const overlapping = [
    region([0, 1, 0], [9, 6, 9]),
    region([0, 3, 0], [9, 9, 9]),
  ];
  assert.deepEqual(edges(...overlapping).sort(), edges(whole).sort());
});

test("regions that are apart have edges of their own", () => {
  const apart = [region([0, 1, 0], [9, 3, 9]), region([0, 5, 0], [9, 7, 9])];
  assert.equal(edges(...apart).length, 24);
});

test("a corner that goes inward has an edge too", () => {
  const bent = edges(
    region([0, 0, 0], [5, 0, 0]),
    region([0, 0, 0], [0, 0, 5]),
  );
  assert.ok(bent.includes("0.5 -0.5 0.5 0.5 -0.5 0.5") === false);
  assert.ok(bent.includes("0.5 -0.5 0.5 0.5 0.5 0.5"));
  assert.equal(bent.length, 18);
});

test("two that only touch along an edge have that edge", () => {
  const found = edges(
    region([0, 0, 0], [0, 0, 0]),
    region([1, 1, 0], [1, 1, 0]),
  );
  assert.ok(found.includes("0.5 0.5 -0.5 0.5 0.5 0.5"));
});

test("nothing has no edges", () => {
  assert.deepEqual(edges(), []);
});
