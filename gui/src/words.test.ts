import assert from "node:assert/strict";
import { test } from "node:test";
import type { Turtle } from "./turtle.ts";
import { canGetHome, fuelOf, inWords, statusOf } from "./words.ts";

function turtle(state: Partial<Turtle>): Turtle {
  return {
    id: 1,
    position: { x: 0, y: 0, z: 0 },
    facing: "north",
    home: null,
    fuel: 0,
    online: true,
    lastSeen: new Date(),
    stopped: false,
    job: null,
    slots: [],
    selectedSlot: 1,
    isAdvanced: false,
    upgrades: { left: null, right: null },
    totals: { moves: 0, dug: 0, placed: 0 },
    ...state,
  };
}

test("a status says the most pressing thing", () => {
  const now = new Date("2026-12-12T20:00:00");
  const lastSeen = new Date("2026-12-12T19:30:00");
  const job = { script: "go_to", state: "running", problem: null } as const;
  const failed = { ...job, state: "failed", problem: "no way" } as const;

  assert.equal(statusOf(turtle({}), now), "Idle");
  assert.equal(statusOf(turtle({ job }), now), "go_to");
  assert.equal(statusOf(turtle({ job, stopped: true }), now), "Stopped");
  const parked = turtle({ job: failed, stopped: true });
  assert.equal(statusOf(parked, now), "go_to failed");
  assert.match(
    statusOf(turtle({ job, stopped: true, online: false, lastSeen }), now),
    /^Offline since 7:30.PM$/,
  );
});

test("a turtle that went offline on another day says which", () => {
  const now = new Date("2026-12-14T08:00:00");
  const lastSeen = new Date("2026-12-12T19:30:00");

  assert.match(statusOf(turtle({ online: false, lastSeen }), now), /Dec 12/);
});

test("fuel is compared with the way home, in moves", () => {
  const home = { x: 10, y: -4, z: 1 };

  assert.equal(
    fuelOf(turtle({ home, fuel: 2703 })),
    "2,703 moves, 15 to get home",
  );
  assert.equal(fuelOf(turtle({ home, fuel: 1 })), "1 move, 15 to get home");
  assert.equal(fuelOf(turtle({ home: null, fuel: 0 })), "0 moves");
});

test("a turtle can get home on just enough fuel", () => {
  const home = { x: 0, y: 0, z: 15 };

  assert.equal(canGetHome(turtle({ home, fuel: 15 })), true);
  assert.equal(canGetHome(turtle({ home, fuel: 14 })), false);
  assert.equal(canGetHome(turtle({ home: null, fuel: 0 })), true);
});

test("totals name only what the turtle has done", () => {
  assert.equal(inWords({ moves: 0, dug: 0, placed: 0 }), "nothing yet");
  assert.equal(inWords({ moves: 1, dug: 0, placed: 0 }), "1 move");
  assert.equal(
    inWords({ moves: 845, dug: 1312, placed: 1 }),
    "845 moves, 1,312 blocks dug, 1 block placed",
  );
});
