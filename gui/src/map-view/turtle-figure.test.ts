import assert from "node:assert/strict";
import { test } from "node:test";
import { Frustum, PerspectiveCamera } from "three";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import type { SheetPictures } from "./sheet-picture.ts";
import { TurtleFigure } from "./turtle-figure.ts";

Object.assign(globalThis, { matchMedia: () => ({ matches: false }) });

function figure(): TurtleFigure {
  const textures = { turtleOf: () => [] } as unknown as Textures;
  return new TurtleFigure(textures, { uniforms: {} } as SheetPictures);
}

function at(x: number, facing: Turtle["facing"] = "east"): Turtle {
  const upgrades = { left: null, right: null };
  const turtle = { position: { x, y: 0, z: 0 }, facing, upgrades };
  return turtle as unknown as Turtle;
}

test("a turtle takes as long to move as it does in the game", () => {
  const turtle = figure();
  turtle.moveTo(at(5), 0);
  assert.equal(turtle.object.position.x, 5);

  turtle.moveTo(at(6), 1000);

  assert.equal(turtle.advance(1200), true);
  assert.equal(turtle.object.position.x, 5.5);
  assert.equal(turtle.advance(1400), false);
  assert.equal(turtle.object.position.x, 6);
});

test("a turtle that only digs stands still", () => {
  const turtle = figure();
  turtle.moveTo(at(5), 0);

  turtle.moveTo(at(5), 1000);

  assert.equal(turtle.advance(1100), false);
});

test("news about a turtle on its way doesn't hold it up", () => {
  const turtle = figure();
  turtle.moveTo(at(5), 0);
  turtle.moveTo(at(6), 1000);

  turtle.advance(1200);
  turtle.moveTo(at(6), 1200);

  assert.equal(turtle.advance(1400), false);
  assert.equal(turtle.object.position.x, 6);
});

test("a turtle that only turns is shown turning", () => {
  const turtle = figure();
  turtle.moveTo(at(5, "east"), 0);

  turtle.moveTo(at(5, "south"), 1000);

  assert.equal(turtle.advance(1200), true);
});

test("a turtle whose next move may bring it into view counts as near", () => {
  const camera = new PerspectiveCamera(90, 1, 0.1, 100);
  camera.position.z = 10;
  camera.updateMatrixWorld();
  const { projectionMatrix, matrixWorldInverse } = camera;
  const view = new Frustum().setFromProjectionMatrix(
    projectionMatrix.clone().multiply(matrixWorldInverse),
  );
  const isNearFrom = (x: number) => {
    const turtle = figure();
    turtle.moveTo(at(x), 0);
    return turtle.isNear(view);
  };

  // From 10 blocks away, the view ends 10 blocks to each side.
  assert.deepEqual([0, 10, 12, 14].map(isNearFrom), [true, true, true, false]);
});

test("a turtle on its way takes some of the light of both places", () => {
  const turtle = figure();
  const lightAt = ({ x }: { x: number }) =>
    x === 5 ? { lamps: 15, sky: 0, water: 2 } : { lamps: 0, sky: 15, water: 0 };
  const light = () => {
    turtle.takeLight(lightAt);
    return turtle.light.toArray();
  };
  turtle.moveTo(at(5), 0);
  assert.deepEqual(light(), [1, 0, 2]);

  turtle.moveTo(at(6), 1000);
  turtle.advance(1100);
  assert.deepEqual(light(), [0.75, 0.25, 1.5]);
  turtle.advance(1400);
  assert.deepEqual(light(), [0, 1, 0]);
});
