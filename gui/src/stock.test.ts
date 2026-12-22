import assert from "node:assert/strict";
import { test } from "node:test";
import {
  aboutStock,
  changedOf,
  heldIn,
  inStacks,
  noneOf,
  type Stock,
  shortCount,
  signed,
} from "./stock.ts";

const stock = (counts: Stock["counts"]): Stock => ({
  counts,
  room: 7465,
  turtle: 14,
  counted: new Date("2026-12-14T00:06:46"),
});

test("what the storage holds comes with what came and went", () => {
  const now = stock({ "a:iron": 100, "a:coal": 20, "a:dirt": 300 });
  const before = stock({ "a:iron": 40, "a:dirt": 300, "a:torch": 8 });
  const held = heldIn(now, before);

  assert.deepEqual(held, [
    { id: "a:dirt", count: 300, change: 0 },
    { id: "a:iron", count: 100, change: 60 },
    { id: "a:coal", count: 20, change: 20 },
    { id: "a:torch", count: 0, change: -8 },
  ]);
  const changed = changedOf(held).map(({ id }) => id);
  assert.deepEqual(changed, ["a:iron", "a:coal", "a:torch"]);
  assert.deepEqual(changedOf(heldIn(now, null)), []);
});

test("a count fits into a slot", () => {
  const counts = [64, 9999, 12_345, 2_550_000];
  assert.deepEqual(counts.map(shortCount), ["64", "9999", "12k", "2.5M"]);
  assert.equal(signed(60), "+60");
  assert.equal(signed(-12_345, true), "-12k");
});

test("a count is told in stacks too", () => {
  assert.equal(inStacks(63), "63");
  assert.equal(inStacks(64), "64 (1 stack)");
  assert.equal(inStacks(200), "200 (3 stacks and 8)");
});

test("a count says how old it is and how much more fits", () => {
  assert.match(
    aboutStock(stock({ "a:iron": 8000, "a:coal": 983 })),
    /^8,983 items, room for 7,465 more\. Turtle 14 counted at 12:06$/,
  );
});

test("a search or a tab without any items says so", () => {
  assert.equal(noneOf("zzzz"), 'Nothing here is called "zzzz"');
  assert.equal(noneOf("zzzz", "7:09"), 'Nothing here is called "zzzz"');
  assert.equal(noneOf("", "7:09"), "Nothing came or went since 7:09");
  assert.equal(noneOf(""), "The storage is empty");
});
