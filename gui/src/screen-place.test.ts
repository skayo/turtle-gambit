import assert from "node:assert/strict";
import { test } from "node:test";
import type { Box } from "./map-view/viewpoint.ts";
import { type Place, placeFor } from "./screen-place.ts";

const FULL = { width: 586, height: 426 };
const SMALLER = { width: 440, height: 320 };
const SMALLEST = { width: 293, height: 213 };
const LIST = { left: 8, top: 8, right: 350, bottom: 180 };
const WIDE = { width: 1440, height: 900 };

type Room = Partial<{
  window: { width: number; height: number };
  list: Box;
  current: Place<typeof FULL>;
}>;

/** Where the screen goes for a turtle at a place, with its name above it. */
function besideTurtleAt(x: number, y: number, room: Room = {}) {
  const turtle = [
    { left: x - 40, top: y - 40, right: x + 40, bottom: y + 40 },
    { left: x - 70, top: y - 90, right: x + 70, bottom: y - 50 },
  ];
  const { window = WIDE, list = LIST, current } = room;
  const sizes = [FULL, SMALLER, SMALLEST] as const;
  const place = placeFor(sizes, { window, list, turtle }, current);
  const covers = (box: Box) =>
    place.box.left < box.right &&
    box.left < place.box.right &&
    place.box.top < box.bottom &&
    box.top < place.box.bottom;
  const { box, size } = place;
  assert.ok(box.left >= 0 && box.right <= window.width);
  assert.ok(box.top >= 0 && box.bottom <= window.height);
  return {
    place,
    size,
    side: `${place.column} ${place.row}`,
    coversTurtle: turtle.some(covers),
    coversList: covers(list),
  };
}

test("the screen starts on the right, or at the bottom of a narrow window", () => {
  const wide = besideTurtleAt(400, 450);
  assert.deepEqual([wide.side, wide.size], ["right middle", FULL]);

  const narrow = besideTurtleAt(350, 300, {
    window: { width: 700, height: 900 },
  });
  assert.deepEqual([narrow.side, narrow.size], ["right bottom", FULL]);
});

test("the screen goes to another side of a turtle that it would cover", () => {
  assert.equal(besideTurtleAt(1300, 450).side, "left middle");
  assert.equal(besideTurtleAt(1130, 300).side, "right bottom");
  assert.equal(besideTurtleAt(1130, 700).side, "right top");
  const narrow = {
    window: { width: 700, height: 900 },
    list: { ...LIST, right: 100 },
  };
  assert.equal(besideTurtleAt(350, 750, narrow).side, "right top");
});

test("the screen keeps off a long list, beside it or in a smaller size", () => {
  const list = { ...LIST, bottom: 700 };
  const { side, size, coversList } = besideTurtleAt(1300, 450, { list });
  assert.deepEqual(
    [side, size, coversList],
    ["beside list middle", FULL, false],
  );

  const window = { width: 1000, height: 700 };
  const small = besideTurtleAt(900, 350, { list, window });
  assert.deepEqual([small.size, small.coversList], [SMALLER, false]);
  assert.equal(small.coversTurtle, false);
});

test("the screen covers the list only if nothing else leaves the turtle in sight", () => {
  const window = { width: 390, height: 844 };
  const list = { ...LIST, right: 240, bottom: 500 };
  const sizes = { window, list };

  const { coversList, coversTurtle, side } = besideTurtleAt(195, 700, sizes);

  assert.deepEqual(
    [side, coversList, coversTurtle],
    ["right top", true, false],
  );
});

test("where it fits nowhere at full size, the screen is smaller", () => {
  const window = { width: 700, height: 900 };

  const { size, side, coversTurtle } = besideTurtleAt(350, 450, { window });

  assert.deepEqual(
    [size, side, coversTurtle],
    [SMALLER, "right bottom", false],
  );
});

test("an open screen stays on its side until the next turtle would be under it", () => {
  const { place: current } = besideTurtleAt(1300, 450);
  assert.equal(current.column, "left");

  assert.equal(besideTurtleAt(700, 450).side, "right middle");
  assert.deepEqual(besideTurtleAt(700, 450, { current }).place, current);
  assert.equal(besideTurtleAt(300, 450, { current }).side, "right middle");
});

test("an open screen can grow on its side, and never shrinks there", () => {
  const window = { width: 700, height: 900 };
  const { place: small } = besideTurtleAt(350, 450, { window });

  const grown = besideTurtleAt(500, 250, { window, current: small });
  assert.deepEqual([grown.side, grown.size], ["right bottom", FULL]);

  const { place: current } = besideTurtleAt(1130, 300);
  const elsewhere = besideTurtleAt(860, 500, { current });
  assert.deepEqual([elsewhere.side, elsewhere.size], ["left middle", FULL]);
});

test("around a turtle that fills the window, the screen covers as little as it can", () => {
  const turtle = [{ left: 100, top: -100, right: 1440, bottom: 1000 }];
  const sizes = [FULL, SMALLER, SMALLEST] as const;

  const { size, column } = placeFor(sizes, {
    window: WIDE,
    list: LIST,
    turtle,
  });

  assert.deepEqual([size, column], [SMALLEST, "left"]);
});

test("a screen wider than the window is cut off as much on both sides", () => {
  const window = { width: 280, height: 900 };

  const { box } = placeFor([SMALLEST], { window, list: LIST, turtle: [] });

  assert.deepEqual([box.left, box.right], [-6, 287]);
});
