import assert from "node:assert/strict";
import { test } from "node:test";
import type { Turtle } from "./turtle.ts";
import { canGetHome, fuelOf, inWords, statusOf, wayHomeOf } from "./words.ts";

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
    ...state,
  };
}

test("a status says the most pressing thing", () => {
  const now = new Date("2026-12-12T20:00:00");
  const lastSeen = new Date("2026-12-12T19:30:00");
  const job = "Strip mine";

  assert.equal(statusOf(turtle({}), now), "Idle");
  assert.equal(statusOf(turtle({ job }), now), "Strip mine");
  assert.equal(statusOf(turtle({ job, stopped: true }), now), "Stopped");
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

test("the way home is counted in moves", () => {
  const home = { x: 10, y: -4, z: 1 };

  assert.equal(wayHomeOf(turtle({ home })), "15 moves away");
  assert.equal(
    wayHomeOf(turtle({ home: { x: 0, y: 1, z: 0 } })),
    "1 move away",
  );
  assert.equal(wayHomeOf(turtle({ home: { x: 0, y: 0, z: 0 } })), "here");
  assert.equal(wayHomeOf(turtle({ home: null })), undefined);
});

test("fuel says when it's too little to get home", () => {
  const home = { x: 0, y: 0, z: 15 };
  const low = turtle({ home, fuel: 14 });

  assert.equal(fuelOf(turtle({ home, fuel: 2703 })), "2,703 moves");
  assert.equal(canGetHome(turtle({ home, fuel: 15 })), true);
  assert.equal(canGetHome(low), false);
  assert.equal(fuelOf(low), "14 moves, too few to get home");
  assert.equal(fuelOf(turtle({ home: null, fuel: 0 })), "0 moves");
});

test("totals name only what the turtle has done", () => {
  assert.equal(inWords({ moves: 0, dug: 0, placed: 0 }), "nothing yet");
  assert.equal(inWords({ moves: 1, dug: 0, placed: 0 }), "1 move so far");
  assert.equal(
    inWords({ moves: 845, dug: 1312, placed: 0 }),
    "845 moves and 1,312 blocks dug so far",
  );
  assert.equal(
    inWords({ moves: 2, dug: 1, placed: 1 }),
    "2 moves, 1 block dug, and 1 block placed so far",
  );
});
