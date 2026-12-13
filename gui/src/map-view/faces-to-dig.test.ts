import assert from "node:assert/strict";
import { test } from "node:test";
import type { Region } from "../region.ts";
import { keyOf, type Position } from "../world.ts";
import { facesToDig } from "./faces-to-dig.ts";

/** How many sides show in some sections, of these regions without the dug places. */
function count(
  digs: Region[],
  dug: Position[] = [],
  origins: Position[] = [{ x: 0, y: 16, z: -16 }],
): number[] {
  const gone = new Set(dug.map(keyOf));
  const isOpen = (place: Position) => gone.has(keyOf(place));
  const isToDig = (place: Position) => !isOpen(place);
  return origins.map((origin) => {
    const { position } = facesToDig(
      { isToDig, isOpen, preview: { digs } },
      origin,
    );
    return position.length / 12;
  });
}

const at = (x: number, y = 20, z = -5): Position => ({ x, y, z });

test("only the outside of what's left to dig has faces", () => {
  assert.deepEqual(count([{ low: at(4), high: at(4) }]), [6]);
  assert.deepEqual(count([{ low: at(4), high: at(6) }]), [14]);
  const cube = { low: at(4, 18, -9), high: at(6, 20, -7) };
  assert.deepEqual(count([cube]), [54]);
  // A hole in the middle has an inside of its own.
  assert.deepEqual(count([cube], [at(5, 19, -8)]), [60]);
});

test("places in two regions count once", () => {
  const regions = [
    { low: at(4), high: at(6) },
    { low: at(5), high: at(8) },
  ];
  assert.deepEqual(count(regions), [22]);
});

test("where a section ends, what goes on in the next one has no face", () => {
  const long = { low: at(12), high: at(19) };
  const sections = [
    { x: 0, y: 16, z: -16 },
    { x: 16, y: 16, z: -16 },
    { x: 32, y: 16, z: -16 },
  ];
  assert.deepEqual(count([long], [], sections), [17, 17, 0]);
});

test("only the sides beside an open place lie on a wall", () => {
  const { triangles } = facesToDig(
    {
      isToDig: ({ x }) => x !== 5,
      isOpen: ({ x }) => x === 5,
      preview: { digs: [{ low: at(4), high: at(6) }] },
    },
    { x: 0, y: 16, z: -16 },
  );
  assert.equal(triangles.solid.length / 6, 2);
  assert.equal(triangles.clear.length / 6, 10);
});

test("a face lies on the side of its block, measured from the section", () => {
  const { position } = facesToDig(
    {
      isToDig: () => true,
      isOpen: () => false,
      preview: { digs: [{ low: at(4), high: at(4) }] },
    },
    { x: 0, y: 16, z: -16 },
  );
  const along = [0, 1, 2].map((axis) =>
    position.filter((_, i) => i % 3 === axis),
  );
  const ends = along.map((all) => [Math.min(...all), Math.max(...all)]);
  assert.deepEqual(ends, [
    [3.5, 4.5],
    [3.5, 4.5],
    [10.5, 11.5],
  ]);
});
