import assert from "node:assert/strict";
import { test } from "node:test";
import type { Turtle } from "./turtle.ts";
import { nameOf, statusOf } from "./words.ts";

function turtle(state: Partial<Turtle>): Turtle {
  return {
    id: 1,
    position: { x: 0, y: 0, z: 0 },
    facing: "north",
    fuel: 0,
    online: true,
    lastSeen: new Date(),
    stopped: false,
    job: null,
    slots: [],
    selectedSlot: 1,
    ...state,
  };
}

test("a block's name reads as it does in the game", () => {
  assert.equal(nameOf("minecraft:deepslate_iron_ore"), "Deepslate Iron Ore");
  assert.equal(nameOf("stone"), "Stone");
});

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
