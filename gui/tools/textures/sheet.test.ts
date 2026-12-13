import assert from "node:assert/strict";
import { test } from "node:test";
import { PNG } from "pngjs";
import { Sheet } from "./sheet.ts";
import { blank, shrinking, TILE_SIZE } from "./tile.ts";

const picture = (width: number) => shrinking(blank(width * TILE_SIZE));

test("pictures of every width get a place of their own", () => {
  const sheet = new Sheet();
  const widths = [1, 4, 1, 2, 1, 1, 2, 1, 4, 2, 1, 1, 2, 4, 1];
  const taken = new Set<string>();
  widths.forEach((width, i) => {
    const [column, row, drawn] = sheet.add(`${i}`, () => picture(width));
    assert.equal(drawn, width);
    assert.equal(column % width, 0);
    assert.equal(row % width, 0);
    for (let x = column; x < column + width; x++) {
      for (let y = row; y < row + width; y++) {
        assert.ok(!taken.has(`${x},${y}`));
        taken.add(`${x},${y}`);
      }
    }
  });
});

test("a picture is drawn once, however often it's asked for", () => {
  const sheet = new Sheet();
  const first = sheet.add("stone", () => picture(1));

  assert.deepEqual(
    sheet.add("stone", () => assert.fail("drawn again")),
    first,
  );
});

test("each level is half the size of the one before", () => {
  const sheet = new Sheet();
  sheet.add("stone", () => picture(1));
  const [full, half] = [0, 1].map((level) => PNG.sync.read(sheet.png(level)));

  assert.equal(half?.width, (full?.width ?? 0) / 2);
  assert.equal(half?.height, (full?.height ?? 0) / 2);
});
