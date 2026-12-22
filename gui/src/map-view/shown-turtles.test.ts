import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import type { SheetPictures } from "./sheet-picture.ts";
import { ShownTurtles } from "./shown-turtles.ts";
import { Viewpoint } from "./viewpoint.ts";

const WINDOW = { width: 1440, height: 900 };

const NAME = { offsetWidth: 140, offsetHeight: 40 };

function makeElement(): HTMLElement {
  const parts = { dataset: {}, style: {}, append() {}, ...NAME };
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
  view.fit(WINDOW);
  view.camera.position.set(0, 0, blocksAway);
  view.camera.lookAt(0, 0, 0);
  view.camera.updateMatrixWorld();
  const at = (place: Vector3, right = 0) => {
    const { x, y } = view.toScreen(place);
    return turtles.at(x + right, y, view)?.id;
  };
  /** Where each name is, by the ID of its turtle, while the view follows one. */
  const namesWhileAt = (id: number, corner = NOWHERE) => {
    const followed = turtles.get(id);
    assert.ok(followed);
    turtles.placeNames(view, followed, corner);
    const tags = Object.keys(places).map((id) => turtles.get(Number(id))?.tag);
    return tags.map(
      (tag) => tag?.element.hidden || tag?.element.style.translate,
    );
  };
  return { turtles, view, at, namesWhileAt };
}

const NOWHERE = { left: 0, top: 0, right: 0, bottom: 0 };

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

test("names close together stay where they are, whichever turtle is followed", () => {
  const row = [0, 1, 2].map((x) => new Vector3(x, 0, 0));
  const { namesWhileAt } = shownFrom(30, { ...row });

  const before = namesWhileAt(0);

  assert.equal(new Set(before).size, 3);
  for (const id of [1, 2]) assert.deepEqual(namesWhileAt(id), before);
});

test("a screen over a turtle moves only the name of the one that it's about", () => {
  const row = [-18, 0, 8].map((x) => new Vector3(x, 0, 0));
  const { view, namesWhileAt } = shownFrom(30, { ...row });
  const before = namesWhileAt(0);

  view.keepClear({ left: 600, top: 200, right: 1300, bottom: 700 });
  assert.deepEqual(namesWhileAt(0), before);

  const [first, second, third] = namesWhileAt(1);
  assert.deepEqual([first, third], [before[0], before[2]]);
  assert.equal(second, `${600 - 140 - 8}px 430px`);
});

test("a name that waits at the edge moves none of the others", () => {
  const places = { 5: new Vector3(60, 0, 0), 8: new Vector3(28, 0, 0) };
  const { namesWhileAt } = shownFrom(30, places);

  const [waiting, name] = namesWhileAt(5);

  assert.match(`${waiting}`, /^1292px /);
  assert.equal(namesWhileAt(8)[1], name);
});

test("beside a screen on the left, a name waits to the right of the screen", () => {
  const { view, turtles, namesWhileAt } = shownFrom(30, {
    5: new Vector3(-9, 0, 0),
  });
  view.keepClear({ left: 0, top: 200, right: 600, bottom: 700 });

  assert.deepEqual(namesWhileAt(5), ["608px 430px"]);
  assert.equal(turtles.get(5)?.tag.overTurtle, undefined);
});

test("the part of a turtle beside its screen can still be clicked", () => {
  const place = new Vector3(0, 0, 0);
  const { view, at } = shownFrom(5, { 5: place });

  view.keepClear({ left: 700, top: 200, right: 1300, bottom: 700 });

  assert.equal(at(place, -50), 5);
});

test("names stay by their turtles while the view turns, and never leap", () => {
  const crowd = Array.from(
    { length: 16 },
    (_, i) => new Vector3((i % 4) * 2, (i % 3) * 4, i % 5),
  );
  const { view, turtles, namesWhileAt } = shownFrom(40, { ...crowd });
  const offsets = () => {
    namesWhileAt(0);
    return crowd.map((place, id) => {
      const box = turtles.get(id)?.tag.overTurtle;
      return (box?.bottom ?? NaN) - view.toScreen(place).y;
    });
  };
  let before = offsets();
  for (let degree = 1; degree <= 360; degree++) {
    const angle = (degree * Math.PI) / 180;
    view.camera.position.set(40 * Math.sin(angle), 30, 40 * Math.cos(angle));
    view.camera.lookAt(0, 0, 0);
    view.camera.updateMatrixWorld();
    const now = offsets();
    if (degree > 1) {
      const leaps = now.map((y, id) => Math.abs(y - (before[id] ?? NaN)));
      assert.ok(Math.max(...leaps) < 100, `${leaps} at ${degree} degrees`);
    }
    const farthest = Math.max(...now.map(Math.abs));
    assert.ok(farthest < 160, `${farthest} px away at ${degree} degrees`);
    before = now;
  }
});

test("where names cover each other, the lower one is on top, or the one that's followed", () => {
  const crowd = Array.from({ length: 12 }, (_, i) => new Vector3(0, i / 9, 0));
  const { turtles, namesWhileAt } = shownFrom(30, { ...crowd });
  const layerOf = (id: number) =>
    Number(turtles.get(id)?.tag.element.style.zIndex);

  namesWhileAt(11);

  assert.ok(layerOf(0) > layerOf(5) && layerOf(5) > layerOf(10));
  assert.ok(layerOf(11) > layerOf(0));
});

test("where names crowd, the one of the turtle that's followed still shows", () => {
  const crowd = Array.from({ length: 30 }, () => new Vector3(0, 0, 0));
  const { turtles, namesWhileAt } = shownFrom(30, { ...crowd });

  namesWhileAt(29);

  const box = turtles.get(29)?.tag.overTurtle;
  assert.ok(box && box.top >= 0 && box.bottom <= WINDOW.height, `${box?.top}`);
});
