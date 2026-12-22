import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import { ClearFaces } from "./clear-faces.ts";

/** Upright panes, 1 wide and high, that each stand at some x. */
function panesAt(...places: number[]): ClearFaces {
  const position = places.flatMap((x) => [x, 0, 0, x, 1, 0, x, 1, 1, x, 0, 1]);
  const clear = places.flatMap((_, pane) =>
    [0, 1, 2, 0, 2, 3].map((corner) => pane * 4 + corner),
  );
  return new ClearFaces({
    position,
    triangles: { solid: [], clear, seaEnd: [] },
  });
}

/** Which pane each pair of triangles belongs to, in the order they're drawn. */
const panesIn = (triangles: number[] | undefined) =>
  triangles
    ?.filter((_, i) => i % 6 === 0)
    .map((corner) => Math.floor(corner / 4));

const from = (x: number) => new Vector3(x, 0.5, 0.5);

test("what's see through is drawn from back to front", () => {
  assert.deepEqual(panesIn(panesAt(0, 7, 3).sortedFrom(from(20))), [0, 2, 1]);
  assert.deepEqual(panesIn(panesAt(0, 7, 3).sortedFrom(from(-20))), [1, 2, 0]);
  assert.deepEqual(panesIn(panesAt(0, 7, 3).sortedFrom(from(4))), [0, 1, 2]);
});

test("both triangles of a face stay whole and together", () => {
  assert.deepEqual(
    panesAt(0, 7).sortedFrom(from(-20)),
    [4, 5, 6, 4, 6, 7, 0, 1, 2, 0, 2, 3],
  );
});

test("the order stays until the eye has moved far enough to matter", () => {
  const near = panesAt(0, 7);
  assert.ok(near.sortedFrom(from(10)));
  assert.equal(near.sortedFrom(from(10.5)), undefined);
  assert.ok(near.sortedFrom(from(11)));

  const far = panesAt(0, 7);
  assert.ok(far.sortedFrom(from(200)));
  assert.equal(far.sortedFrom(from(205)), undefined);
  assert.ok(far.sortedFrom(from(215)));
});

test("a mesh with nothing see through has nothing to sort", () => {
  assert.equal(panesAt().sortedFrom(from(5)), undefined);
});
