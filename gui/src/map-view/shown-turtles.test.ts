import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import type { SheetPictures } from "./sheet-picture.ts";
import { ShownTurtles } from "./shown-turtles.ts";
import { Viewpoint } from "./viewpoint.ts";

const WINDOW = { width: 1440, height: 900 };

function makeElement(): HTMLElement {
  const parts = { dataset: {}, style: {}, append() {} };
  return Object.assign(new EventTarget(), parts) as unknown as HTMLElement;
}
Object.assign(globalThis, {
  matchMedia: () => ({ matches: false }),
  document: { createElement: makeElement },
});

/** Turtles by their IDs, seen from far enough that each is small, or closer. */
function shownFrom(blocksAway: number, places: Record<number, Vector3>) {
  const textures = { turtleOf: () => [] } as unknown as Textures;
  const pictures = { uniforms: {} } as SheetPictures;
  const turtles = new ShownTurtles(
    textures,
    pictures,
    () => {},
    () => {},
  );
  for (const [id, { x, y, z }] of Object.entries(places)) {
    const isWell = { online: true, home: null, fuel: 1 };
    const turtle = { id: Number(id), position: { x, y, z }, ...isWell };
    turtles.show({ ...turtle, facing: "north" } as Turtle, 0);
  }
  const canvas = Object.assign(makeElement(), { ownerDocument: makeElement() });
  const view = new Viewpoint(
    canvas,
    () => {},
    () => {},
    () => true,
  );
  view.fit(WINDOW, undefined);
  view.camera.position.set(0, 0, blocksAway);
  view.camera.lookAt(0, 0, 0);
  view.camera.updateMatrixWorld();
  const at = (place: Vector3, right = 0) => {
    const { x, y } = view.toScreen(place);
    return turtles.at(x + right, y, view)?.id;
  };
  return { turtles, at };
}

test("a turtle far away is as easy to hit as a button", () => {
  const place = new Vector3(0, 0, 0);
  const { at } = shownFrom(100, { 5: place });

  assert.equal(at(place, 23), 5);
  assert.equal(at(place, 25), undefined);
});

test("of two turtles close together, the one under the pointer is meant", () => {
  const [five, eight] = [new Vector3(0, 0, 0), new Vector3(1, 0, -1)];
  const { at } = shownFrom(100, { 5: five, 8: eight });

  assert.equal(at(five), 5);
  assert.equal(at(eight), 8);
});

test("a turtle in front of another one hides it from the pointer", () => {
  const [behind, inFront] = [new Vector3(0, 0, -4), new Vector3(0.2, 0, 0)];
  const { at } = shownFrom(5, { 5: behind, 8: inFront });

  assert.equal(at(behind), 8);
});

test("only a turtle that the view can't see has a line around it", () => {
  const [inSight, hidden] = [new Vector3(0, 0, 0), new Vector3(0, -4, 0)];
  const { turtles } = shownFrom(10, { 5: inSight, 8: hidden });

  turtles.glowUnless(({ y }) => y === 0);

  const layersOf = (id: number) =>
    turtles.get(id)?.figure.object.children.filter((layer) => layer.visible);
  assert.equal(layersOf(5)?.length, 2);
  assert.equal(layersOf(8)?.length, 3);
});
