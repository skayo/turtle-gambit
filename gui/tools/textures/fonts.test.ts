import assert from "node:assert/strict";
import { test } from "node:test";
import opentype from "opentype.js";
import { fontFrom } from "./fonts.ts";
import { blank } from "./tile.ts";

const RING = ["###", "#.#", "###"];
const DOTS = ["#.", ".#"];
const PIXEL = 128;

function lettersOf(drawn: Record<string, string[]>, isMonospaced: boolean) {
  const picture = blank(16 * 8);
  for (const [letter, rows] of Object.entries(drawn)) {
    const code = letter.charCodeAt(0);
    const [left, top] = [(code % 16) * 8, Math.floor(code / 16) * 8];
    rows.forEach((row, y) => {
      [...row].forEach((pixel, x) => {
        const at = (top + y) * picture.width + left + x;
        picture.data[at * 4 + 3] = pixel === "#" ? 255 : 0;
      });
    });
  }
  const font = fontFrom(picture, {
    texture: "",
    cell: { width: 8, height: 8, margin: 0 },
    letter: { width: 8, height: 8 },
    isMonospaced,
  });
  return opentype.parse(font.slice().buffer);
}

function cornersOf(font: opentype.Font, letter: string): number[] {
  const corners: number[] = [];
  for (const { type } of font.charToGlyph(letter).path.commands) {
    if (type === "M") corners.push(1);
    if (type === "L") corners.push((corners.pop() ?? 0) + 1);
  }
  return corners.sort((a, b) => b - a);
}

test("a letter is its outline and the holes in it, not a pile of pixels", () => {
  const font = lettersOf({ o: RING }, false);

  assert.deepEqual(cornersOf(font, "o"), [12, 4]);
});

test("pixels that touch at a corner are both drawn", () => {
  const { path } = lettersOf({ x: DOTS }, false).charToGlyph("x");
  const { x1, y1, x2, y2 } = path.getBoundingBox();

  assert.deepEqual([x2 - x1, y2 - y1], [2 * PIXEL, 2 * PIXEL]);
});

test("a letter is as wide as its ink, unless all are the same width", () => {
  const widthIn = (isMonospaced: boolean, letter: string) =>
    lettersOf({ o: RING, x: DOTS }, isMonospaced).charToGlyph(letter)
      .advanceWidth;

  assert.equal(widthIn(false, "o"), 4 * PIXEL);
  assert.equal(widthIn(false, "x"), 3 * PIXEL);
  assert.equal(widthIn(true, "o"), 8 * PIXEL);
  assert.equal(widthIn(true, "x"), 8 * PIXEL);
});
