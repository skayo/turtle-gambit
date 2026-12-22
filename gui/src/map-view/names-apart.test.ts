import assert from "node:assert/strict";
import { test } from "node:test";
import { NamesApart } from "./names-apart.ts";

const [WIDTH, HEIGHT] = [140, 40];

/** A name of a turtle whose place in the window is under its middle. */
function homeAt(x: number, y: number) {
  const box = {
    left: x - WIDTH / 2,
    top: y - HEIGHT,
    right: x + WIDTH / 2,
    bottom: y,
  };
  return { box, highest: 0, lowest: 900 };
}

/** How far each name is under its turtle's place, for turtles by their IDs. */
function shiftsIn(apart: NamesApart, places: Record<number, [number, number]>) {
  const at = Object.entries(places);
  const homes = new Map(at.map(([id, [x, y]]) => [Number(id), homeAt(x, y)]));
  const boxes = apart.place(homes);
  return at.map(([id, [, y]]) => (boxes.get(Number(id))?.bottom ?? NaN) - y);
}

test("a name with room around it is right over its turtle", () => {
  const places: Record<number, [number, number]> = {
    5: [300, 300],
    8: [300, 360],
    9: [500, 300],
  };
  assert.deepEqual(shiftsIn(new NamesApart(), places), [0, 0, 0]);
});

test("two names in one place make room for each other, one up and one down", () => {
  const [upper = 0, lower = 0] = shiftsIn(new NamesApart(), {
    5: [300, 300],
    8: [320, 310],
  });

  assert.ok(upper < 0 && lower > 0, `${upper}, ${lower}`);
  assert.ok(lower + 10 - upper >= HEIGHT, "they cover each other");
  assert.ok(Math.max(-upper, lower) <= HEIGHT / 2);
});

test("as a turtle passes others, all of their names move gradually", () => {
  const apart = new NamesApart();
  const at = (x: number) =>
    shiftsIn(apart, { 5: [x, 290], 8: [300, 300], 9: [300, 306] });
  let before = at(100);
  let farthest = 0;
  for (let x = 100; x <= 500; x++) {
    const now = at(x);
    const moved = now.map((shift, i) => Math.abs(shift - (before[i] ?? NaN)));
    assert.ok(Math.max(...moved) <= 3, `${moved} px at ${x}`);
    farthest = Math.max(farthest, Math.abs(now[0] ?? 0));
    before = now;
  }
  assert.ok(farthest > 20);
  assert.equal(before[0], 0);
});

test("a name doesn't go back and forth while two turtles are as high", () => {
  const apart = new NamesApart();
  const at = (y: number) => shiftsIn(apart, { 5: [300, y], 8: [300, 300] })[0];
  const isUp = [298, 302, 297, 303, 299, 301].map((y) => (at(y) ?? 0) < 0);
  assert.deepEqual(new Set(isUp), new Set([true]));

  assert.ok((at(330) ?? 0) > 0, "it's still over a turtle that's far lower");
});

test("in a crowd, names cover each other instead of going far away", () => {
  const crowd = Array.from({ length: 12 }, (): [number, number] => [300, 450]);
  const shifts = shiftsIn(new NamesApart(), { ...crowd });

  assert.equal(new Set(shifts).size, 12);
  assert.ok(Math.max(...shifts.map(Math.abs)) < 200, `${shifts}`);
});

test("a name stays in the window when others push it", () => {
  const places: Record<number, [number, number]> = {
    5: [300, 40],
    8: [300, 42],
  };
  const [upper, lower = 0] = shiftsIn(new NamesApart(), places);
  assert.equal(upper, 0);
  assert.ok(lower + 2 + 10 >= HEIGHT, "the lower one doesn't make up for it");
});
