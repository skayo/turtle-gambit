import assert from "node:assert/strict";
import { test } from "node:test";
import { type Mesh, ShaderMaterial, Vector3 } from "three";
import { keyOf, type Position } from "../world.ts";
import type { Faces } from "./faces.ts";
import { Sections } from "./sections.ts";

const NO_FACES: Faces = {
  position: [],
  uv: [],
  tile: [],
  color: [],
  light: [],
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

test("where only the light changed, a section keeps its faces", () => {
  const lit: string[] = [];
  const faces = { ...NO_FACES, light: [0, 1, 0] };
  const sections = new Sections(
    () => faces,
    [{ materials: [new ShaderMaterial()], order: 0 }],
    (origin) => {
      lit.push(keyOf(origin));
      return [1, 0, 0];
    },
  );
  sections.cover({ low: at(0, 0, 0), high: at(47, 15, 15) });
  sections.refresh();
  const lightOf = () =>
    (sections.object.children as Mesh[]).map(({ geometry }) => [
      ...geometry.getAttribute("light").array,
    ]);
  const before = (sections.object.children as Mesh[]).map((m) => m.geometry);

  // It shows two blocks away, and what's made anew has its light already.
  sections.lightChanged({ low: at(17), high: at(29) });
  sections.changed(at(24));
  sections.refresh();
  assert.deepEqual(lit, ["0,0,0"]);
  assert.deepEqual(lightOf(), [
    [1, 0, 0],
    [0, 1, 0],
    [0, 1, 0],
  ]);
  const after = (sections.object.children as Mesh[]).map((m) => m.geometry);
  assert.deepEqual(
    after.map((geometry, i) => geometry === before[i]),
    [true, false, true],
  );

  sections.refresh();
  assert.equal(lit.length, 1);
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

test("what's see through is put in order behind the solid faces, for an eye", () => {
  const square = (x: number) => [x, 0, 0, x, 1, 0, x, 1, 1, x, 0, 1];
  const triangles = (first: number) =>
    [0, 1, 2, 0, 2, 3].map((corner) => first * 4 + corner);
  const faces: Faces = {
    ...NO_FACES,
    position: [...square(1), ...square(2), ...square(9)],
    triangles: {
      solid: triangles(0),
      clear: [...triangles(1), ...triangles(2)],
    },
  };
  const sections = new Sections(
    () => faces,
    [{ materials: [new ShaderMaterial()], order: 0 }],
  );
  sections.cover({ low: at(20), high: at(20) });
  const [mesh] = sections.object.children as Mesh[];
  const drawn = () =>
    [...(mesh?.geometry.index?.array ?? [])]
      .filter((_, i) => i % 6 === 0)
      .map((corner) => corner / 4);

  sections.refresh();
  assert.deepEqual(drawn(), [0, 1, 2]);
  // The section starts at x 16, so its faces are at 17, 18, and 25.
  sections.refresh(new Vector3(0, 0, 0));
  assert.deepEqual(drawn(), [0, 2, 1]);
  sections.refresh(new Vector3(40, 0, 0));
  assert.deepEqual(drawn(), [0, 1, 2]);
});

test("nearer sections are drawn later in their pass, and never in the next", () => {
  const { sections } = sectionsMade([2, 3]);
  sections.cover({ low: at(0), high: at(40) });
  const meshes = sections.object.children as Mesh[];
  const drawnFrom = (x: number) => {
    sections.refresh(new Vector3(x, 8, 8));
    return meshes
      .toSorted((a, b) => a.renderOrder - b.renderOrder)
      .map((mesh) => [Math.floor(mesh.renderOrder), mesh.position.x]);
  };

  assert.deepEqual(drawnFrom(100), [
    [2, 0],
    [2, 16],
    [2, 32],
    [3, 0],
    [3, 16],
    [3, 32],
  ]);
  assert.deepEqual(
    drawnFrom(9).map(([, x]) => x),
    [32, 16, 0, 32, 16, 0],
  );
});
