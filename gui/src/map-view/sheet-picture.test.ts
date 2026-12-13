import assert from "node:assert/strict";
import { test } from "node:test";
import type { Animation } from "../pack-index.ts";
import { SheetPictures } from "./sheet-picture.ts";

const TICK = 50;
const LAVA: Animation = {
  frames: [
    [1, 0, 2],
    [2, 0, 3],
  ],
};
const MAGMA: Animation = {
  frames: [
    [5, 5, 4],
    [6, 6, 4],
  ],
  fades: true,
};

/** The frame an animation shows, the next one, and how much of that shows. */
function shown(pictures: SheetPictures, animation: number) {
  const { data, width } = pictures.uniforms.frames.value.image;
  const now = animation * 4;
  const next = (animation + width) * 4;
  const numbers = [...(data ?? [])];
  return {
    frame: numbers.slice(now, now + 2),
    next: numbers.slice(next, next + 2),
    share: numbers[now + 2],
  };
}

test("each frame shows for its ticks, over and over", () => {
  const pictures = new SheetPictures([], [MAGMA, LAVA]);
  const columns = Array.from({ length: 12 }, (_, tick) => {
    pictures.showAt(tick * TICK + 1);
    return shown(pictures, 1).frame[0];
  });

  assert.deepEqual(columns, [1, 1, 2, 2, 2, 1, 1, 2, 2, 2, 1, 1]);
});

test("a frame that fades turns into the next one tick by tick", () => {
  const pictures = new SheetPictures([], [LAVA, MAGMA]);
  const at = (tick: number) => {
    pictures.showAt(tick * TICK);
    return shown(pictures, 1);
  };

  assert.deepEqual(at(3), { frame: [5, 5], next: [6, 6], share: 0.75 });
  assert.deepEqual(at(4), { frame: [6, 6], next: [5, 5], share: 0 });
  assert.equal(shown(pictures, 0).share, 0);
});

test("the map can rest until a picture in view changes", () => {
  const pictures = new SheetPictures([], [LAVA, MAGMA]);
  const [lava, magma] = [0, 1];

  assert.equal(pictures.untilChange([lava], 10), 2 * TICK - 10);
  assert.equal(pictures.untilChange([lava], 2 * TICK), 3 * TICK);
  assert.equal(pictures.untilChange([lava, magma], 10), TICK - 10);
  assert.equal(pictures.untilChange([], 10), Number.POSITIVE_INFINITY);
});
