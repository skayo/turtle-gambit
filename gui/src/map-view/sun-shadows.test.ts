import assert from "node:assert/strict";
import { test } from "node:test";
import { Vector3 } from "three";
import { TOWARD_SUN } from "./sun.ts";
import { ShadowArea } from "./sun-shadows.ts";

const EXTENT = { across: 96, pixels: 4096 };
const DECK = new Vector3(0, 64, 0);

/** How often the shadows are drawn while the view goes along a line. */
function timesDrawn(area: ShadowArea, from: Vector3, by: Vector3): number {
  let times = 0;
  for (let share = 0; share <= 1; share += 0.001) {
    const focus = from.clone().addScaledVector(by, share);
    times += Number(area.moveTo(focus, 1));
  }
  return times;
}

test("the shadows stay as they are until something changes", () => {
  const area = new ShadowArea(EXTENT);
  assert.equal(area.moveTo(DECK, 1), true);
  assert.equal(area.moveTo(DECK, 1), false);
  assert.equal(area.moveTo(DECK, 2), true);
  assert.equal(area.moveTo(DECK, 2), false);
});

test("they're drawn again once the view has moved far, and not on the way", () => {
  const area = new ShadowArea(EXTENT);
  area.moveTo(DECK, 1);
  const alongSun = new Vector3(TOWARD_SUN.z, 0, -TOWARD_SUN.x).normalize();
  assert.equal(timesDrawn(area, DECK, alongSun.clone().multiplyScalar(9)), 0);
  const far = timesDrawn(area, DECK, alongSun.clone().multiplyScalar(120));
  assert.ok(far >= 5 && far <= 11, `${far} times over 120 blocks`);
});

test("the view can go back and forth over a line without drawing them", () => {
  const area = new ShadowArea(EXTENT);
  timesDrawn(area, DECK, new Vector3(20, 0, 0));
  const there = DECK.clone().setX(DECK.x + 20);
  for (let i = 0; i < 10; i++) {
    assert.equal(timesDrawn(area, there, new Vector3(-2, 0, 0)), 0);
  }
});

test("the area moves by whole pixels, so that no shadow's edge does", () => {
  const area = new ShadowArea(EXTENT);
  const pixel = EXTENT.across / EXTENT.pixels;
  for (const x of [0, 13.7, 55.21, -300.3]) {
    area.moveTo(new Vector3(x, 64, 2 * x), 1);
    for (const at of area.middle.toArray()) {
      assert.ok(Number.isInteger(at / pixel), `${at / pixel} pixels`);
    }
  }
});
