import assert from "node:assert/strict";
import { test } from "node:test";
import { type Mesh, ShaderMaterial } from "three";
import { keyOf, type Position } from "../world.ts";
import type { Faces } from "./faces.ts";
import { Sections } from "./sections.ts";

const NO_FACES: Faces = {
  position: [],
  uv: [],
  tile: [],
  color: [],
  triangles: { solid: [], clear: [] },
  moving: new Set(),
};

/** Sections that write down which of them were made, by their origins. */
function sectionsMade(orders = [0]) {
  const made: string[] = [];
  const sections = new Sections(
    (origin) => {
      made.push(keyOf(origin));
      return NO_FACES;
    },
    orders.map((order) => ({ materials: [new ShaderMaterial()], order })),
  );
  const refresh = () => {
    made.length = 0;
    sections.refresh();
    return made.toSorted();
  };
  return { sections, refresh };
}

const at = (x: number, y = 5, z = 5): Position => ({ x, y, z });

test("every section that a region reaches into is drawn", () => {
  const { sections, refresh } = sectionsMade();
  sections.cover({ low: at(-1, 15, 3), high: at(16, 16, 33) });

  const origins = [-16, 0, 16].flatMap((x) =>
    [0, 16].flatMap((y) => [0, 16, 32].map((z) => `${x},${y},${z}`)),
  );
  assert.deepEqual(refresh(), origins.toSorted());
  assert.deepEqual(refresh(), []);
});

test("a change makes the sections again that its place touches", () => {
  const { sections, refresh } = sectionsMade();
  sections.cover({ low: at(0, 0, 0), high: at(47, 15, 15) });
  refresh();

  sections.changed(at(20));
  assert.deepEqual(refresh(), ["16,0,0"]);
  sections.changed(at(16));
  assert.deepEqual(refresh(), ["0,0,0", "16,0,0"]);
  sections.changed(at(200));
  assert.deepEqual(refresh(), []);
});

test("each pass draws every section, in its turn", () => {
  const { sections, refresh } = sectionsMade([2, 3]);
  sections.cover({ low: at(0), high: at(20) });
  refresh();

  const meshes = sections.object.children as Mesh[];
  const turns = meshes.map(({ position: { x }, renderOrder }) => [
    x,
    renderOrder,
  ]);
  assert.deepEqual(turns, [
    [0, 2],
    [0, 3],
    [16, 2],
    [16, 3],
  ]);
});
