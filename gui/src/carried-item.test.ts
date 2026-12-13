import assert from "node:assert/strict";
import { test } from "node:test";
import { carriedItem } from "./carried-item.ts";

const CLEAR = [0, 0, 0, 0];
const TEAL = [0, 255, 255, 255];
const BROWN = [102, 51, 0, 255];

/** A picture two pixels wide, drawn row by row from the top. */
const pictureOf = (...pixels: number[][]) => ({
  data: new Uint8ClampedArray(pixels.flat()),
  width: 2,
  height: pixels.length / 2,
});

test("two pixels that touch have no sides between them", () => {
  const apart = carriedItem(pictureOf(TEAL, CLEAR, CLEAR, BROWN), "left");
  const touching = carriedItem(pictureOf(TEAL, BROWN, CLEAR, CLEAR), "left");

  assert.equal(apart.length, 12);
  assert.equal(touching.length, 10);
});

test("an item hangs flat on its side of the turtle, its top to the front", () => {
  const picture = pictureOf(TEAL, TEAL, BROWN, BROWN);
  for (const side of ["left", "right"] as const) {
    const quads = carriedItem(picture, side);
    const outward = side === "left" ? "west" : "east";
    const isBeside = (x: number) =>
      side === "left" ? x < 2 / 16 : x > 14 / 16;
    assert.ok(
      quads.every(({ corners }) => corners.every(([x]) => isBeside(x))),
    );

    const shown = quads.filter(({ direction }) => direction === outward);
    assert.equal(shown.length, 4);
    for (const { corners, color } of shown) {
      const isTop = color?.[0] === 0;
      const isInFront = corners.every(([, , z]) => z <= 0.5);
      assert.equal(isInFront, isTop);
    }
  }
});
