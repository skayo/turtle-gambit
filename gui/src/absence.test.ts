import assert from "node:assert/strict";
import { test } from "node:test";
import { Absence } from "./absence.ts";

const MINUTE = 60_000;

test("whoever comes back after a while is noticed once", ({ mock }) => {
  mock.timers.enable({ apis: ["Date"], now: 100 * MINUTE });
  const page = new EventTarget();
  const notes = new Map<string, string>();
  const storage = {
    getItem: (key: string) => notes.get(key) ?? null,
    setItem: (key: string, value: string) => notes.set(key, value),
  };
  const returns: number[] = [];
  const note = (since: Date) => returns.push(since.getTime() / MINUTE);
  const open = (page: EventTarget) => new Absence(page, storage, note);
  const move = (page: EventTarget) =>
    page.dispatchEvent(new Event("pointermove"));

  open(page);
  move(page);
  mock.timers.tick(9 * MINUTE);
  move(page);
  assert.deepEqual(returns, []);
  mock.timers.tick(30 * MINUTE);
  move(page);
  move(page);
  assert.deepEqual(returns, [109]);

  mock.timers.tick(60 * MINUTE);
  const openedAgain = new EventTarget();
  open(openedAgain);
  assert.deepEqual(returns, [109]);
  move(openedAgain);
  assert.deepEqual(returns, [109, 139]);
});

test("a browser that remembers nothing is fine", () => {
  const refuses = () => {
    throw new Error("SecurityError");
  };
  const page = new EventTarget();
  const notes = { getItem: refuses, setItem: refuses };
  new Absence(page, notes, () => assert.fail("nobody was away"));
  assert.doesNotThrow(() => page.dispatchEvent(new Event("keydown")));
});
