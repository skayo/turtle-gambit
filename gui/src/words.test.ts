import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { Answer } from "./answer.ts";
import type { Job, Turtle } from "./turtle.ts";
import {
  aboutOf,
  clockOf,
  effectOf,
  endOf,
  failureOf,
  fuelOf,
  inWords,
  lostAnswer,
  needsFuel,
  nextAfter,
  noticesOf,
  plannedName,
  saidOf,
  statusOf,
  titleOf,
} from "./words.ts";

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
    parked: false,
    job: null,
    idleSince: null,
    slots: [],
    selectedSlot: 1,
    isAdvanced: false,
    upgrades: { left: null, right: null },
    totals: { moves: 0, dug: 0, placed: 0 },
    ...state,
  };
}

const NOW = new Date("2026-12-12T20:00:00");
const AT_WORK = {
  script: "go_to",
  arguments: {},
  state: "running",
  problem: null,
} as const;
const FAILED = { ...AT_WORK, state: "failed", problem: "no way" } as const;
const CUT_OFF = { ...AT_WORK, state: "cut off", problem: "gone" } as const;
const WAITING = { ...CUT_OFF, state: "waiting" } as const;

const statusIn = (state: Partial<Turtle>) =>
  statusOf(turtle({ fuel: 100, ...state }), NOW);

test("a status says the most pressing thing", () => {
  const troubles: Partial<Turtle>[] = [
    { online: false, lastSeen: NOW },
    { job: FAILED },
    { fuel: 0 },
    { stopped: true },
    {},
  ];
  const briefs = troubles.map((_, i) => {
    const allFromHere = Object.assign({}, ...troubles.slice(i).reverse());
    return statusIn(allFromHere).brief;
  });

  assert.deepEqual(briefs, [
    "Offline",
    "Needs help",
    "Needs fuel",
    "Stopped",
    "Idle",
  ]);
});

test("only what needs a person is trouble", () => {
  const isTrouble = (state: Partial<Turtle>) => statusIn(state).isTrouble;
  const home = { x: 60, y: 0, z: 60 };

  assert.equal(isTrouble({ online: false }), true);
  assert.equal(isTrouble({ job: FAILED }), true);
  assert.equal(isTrouble({ fuel: 0 }), true);
  assert.equal(isTrouble({ home }), true);

  assert.equal(isTrouble({}), false);
  assert.equal(isTrouble({ job: AT_WORK }), false);
  assert.equal(isTrouble({ job: CUT_OFF }), false);
  assert.equal(isTrouble({ stopped: true }), false);
});

test("a turtle at work says so only on its own screen", () => {
  const saidIn = (state: Partial<Turtle>) => {
    const { brief, full } = statusIn({ job: AT_WORK, ...state });
    return [brief, full];
  };

  assert.deepEqual(saidIn({}), ["", "go_to"]);
  assert.deepEqual(saidIn({ stopped: true }), ["Stopped", "Stopped in go_to"]);
});

test("a job that tells how far it is says so, rounded down", () => {
  const fullAt = (shareDone: number, state: Partial<Turtle> = {}) =>
    statusOf(turtle({ fuel: 100, job: AT_WORK, ...state }), NOW, shareDone)
      .full;

  assert.deepEqual(
    [0, 0.129, 0.999, 1].map((share) => fullAt(share)),
    ["go_to 0%", "go_to 12%", "go_to 99%", "go_to 100%"],
  );
  assert.equal(fullAt(0.5, { stopped: true }), "Stopped in go_to 50%");
  assert.equal(fullAt(0.5, { job: FAILED }), "Needs help");
  assert.equal(fullAt(0.5, { job: null }), "Idle");
});

test("a job says what it works on, as far as that can be told", () => {
  const about = (given: Job["arguments"]) =>
    aboutOf({ ...AT_WORK, arguments: given });

  assert.equal(about({ plan: "house", x: 4, y: 64, z: -9 }), "house");
  assert.equal(about({ count: 64, item: "minecraft:raw_iron" }), "Raw Iron");
  assert.equal(about({ x: 4, y: 64, z: -9, look: false }), "4 64 -9");
  assert.equal(about({ x1: 0, z1: 0, x2: 9, z2: 9, y: 26 }), "y 26");
  assert.equal(about({ places: [[1, 2, 3]] }), undefined);

  const job = { ...AT_WORK, script: "build", arguments: { plan: "house" } };
  const status = statusOf(turtle({ fuel: 100, job }), NOW, 0.5);
  assert.equal(status.full, "build house 50%");
});

test("an idle turtle says since when", () => {
  const idleSince = new Date("2026-12-12T18:03:00");
  assert.match(statusIn({ idleSince }).full, /^Idle since 6:03/);
  const parked = statusIn({ idleSince, parked: true }).full;
  assert.equal(parked, "Idle until you resume it");
});

test("work that hasn't started says whose it is", () => {
  assert.equal(plannedName({ turtle: 7 }), "Turtle 7");
  assert.equal(plannedName({ turtle: null }), "Goal");
});

test("work that hasn't started says what has been answered, and if it was read", () => {
  const said = (...answers: Partial<Answer>[]) =>
    saidOf(
      answers.map((answer) => ({
        preview: "not started a",
        verdict: null,
        note: "",
        heard: false,
        ...answer,
      })),
    );

  assert.equal(said(), "");
  assert.equal(said({ verdict: "accept" }), "Accepted, waiting for the agent");
  assert.equal(
    said({ verdict: "retry", heard: true }),
    "Retry sent, the agent has read it",
  );
  assert.equal(said({ note: "why?" }), "Note sent, waiting for the agent");
  assert.equal(
    said({ verdict: "accept", heard: true }, { note: "with oak" }),
    "Accepted, waiting for the agent",
  );
});

test("an answer that didn't count says whose it was and why", () => {
  assert.equal(lostAnswer({ turtle: 7 }, "too late"), "Turtle 7: too late");
  assert.equal(
    lostAnswer({ turtle: null }),
    "Goal: the answer didn't get through. Try again",
  );
});

test("a turtle that goals skip says so while it has nothing to do", () => {
  const { brief, full, isTrouble } = statusIn({ parked: true });

  assert.deepEqual([brief, isTrouble], ["Idle", false]);
  assert.equal(full, "Idle until you resume it");
  assert.equal(statusIn({ parked: true, stopped: true }).full, "Stopped");
  assert.equal(statusIn({ parked: true, job: AT_WORK }).full, "go_to");
});

test("an offline turtle says since when, or since which day", () => {
  const since = (lastSeen: string) =>
    statusIn({ online: false, lastSeen: new Date(lastSeen) }).full;

  assert.match(since("2026-12-12T19:30:00"), /^Offline since 7:30.PM$/);
  assert.equal(since("2026-12-09T19:30:00"), "Offline since Dec 9");
});

test("the time before a line is short", () => {
  assert.equal(clockOf(new Date("2026-12-12T19:05:59")), "7:05");
});

test("a turtle that's resumed carries on, or gets jobs from goals again", () => {
  const effect = (state: Partial<Turtle>) => effectOf("resume", turtle(state));

  assert.equal(effect({ job: AT_WORK }), "It carries on with go_to");
  const parked = { parked: true, job: FAILED };
  assert.equal(effect(parked), "Goals give it jobs again");
  assert.equal(effect({}), "");
});

test("a button that did nothing names the command to run instead", () => {
  const five = turtle({ id: 5 });
  assert.equal(failureOf("stop", five), "Stop failed. Run turtles stop 5");
  assert.equal(
    failureOf("resume", five),
    "Resume failed. Run turtles resume 5",
  );
});

test("a job that ended badly says why", () => {
  assert.equal(endOf(AT_WORK), undefined);
  assert.equal(endOf(FAILED), "go_to failed: no way");
  assert.equal(endOf(CUT_OFF), "go_to was cut off: gone");
  assert.equal(endOf(WAITING), "go_to was cut off: gone");
  assert.equal(endOf({ ...FAILED, problem: null }), "go_to failed");
});

test("a job that ended badly says what comes next", () => {
  assert.equal(nextAfter(FAILED), "Fix that, then press Resume");
  assert.equal(nextAfter(WAITING), "It carries on once it's back");
  assert.equal(nextAfter(CUT_OFF), undefined);
});

const fleetOf = (...turtles: readonly Turtle[]) => {
  return { link: "live" as const, turtles, unplaced: [] };
};

test("the browser's tab says what's wrong with any of the turtles", () => {
  const well = turtle({ id: 5, fuel: 100 });
  const failed = turtle({ id: 8, fuel: 100, job: FAILED });
  const empty = turtle({ id: 12, fuel: 0 });

  assert.equal(titleOf(fleetOf(well), NOW), "Turtle Gambit");
  assert.equal(
    titleOf(fleetOf(well, failed, empty), NOW),
    "Turtle 8: Needs help, Turtle 12: Needs fuel",
  );
});

test("a turtle that nobody has told where it is gets a line", () => {
  const fleet = fleetOf(turtle({ id: 5, job: FAILED }));
  assert.deepEqual(noticesOf(fleet), []);

  const words = "Tell turtle 3 where it is: turtles position 3 X Y Z FACING";
  assert.deepEqual(noticesOf({ ...fleet, unplaced: [3] }), [
    { words, isTrouble: false },
  ]);
});

test("while the control server is gone, the page says only that", () => {
  const fleet = fleetOf(turtle({ job: FAILED }));
  const lost = { ...fleet, link: "lost" as const, unplaced: [3] };

  const [notice, ...more] = noticesOf(lost);

  assert.deepEqual(more, []);
  assert.match(notice?.words ?? "", /control server isn't answering/);
  assert.equal(notice?.isTrouble, true);
  assert.equal(titleOf(lost, NOW), notice?.words);
});

test("the page says that the map is loading in the words that it opens with", () => {
  const page = readFileSync(new URL("../index.html", import.meta.url), "utf8");
  const loading = { ...fleetOf(), link: "loading" as const };

  const [notice, ...more] = noticesOf(loading);

  assert.deepEqual(more, []);
  assert.equal(notice?.isTrouble, false);
  assert.ok(notice && page.includes(`<p class="notice">${notice.words}</p>`));
});

test("a page without a turtle says so", () => {
  const [notice] = noticesOf(fleetOf());
  assert.equal(notice?.words, "No turtle has connected yet");
});

test("fuel is compared with the way home, in moves", () => {
  const home = { x: 10, y: -4, z: 1 };

  assert.equal(
    fuelOf(turtle({ home, fuel: 2703 })),
    "2,703 moves, 15 to get home",
  );
  assert.equal(fuelOf(turtle({ home, fuel: 1 })), "1 move, 15 to get home");
  assert.equal(
    fuelOf(turtle({ home, position: home, fuel: 2703 })),
    "2,703 moves, at home",
  );
  assert.equal(fuelOf(turtle({ home: null, fuel: 0 })), "0 moves");
});

test("a turtle needs fuel if it has too little to get home, or none", () => {
  const home = { x: 0, y: 0, z: 15 };

  assert.equal(needsFuel(turtle({ home, fuel: 15 })), false);
  assert.equal(needsFuel(turtle({ home, fuel: 14 })), true);
  assert.equal(needsFuel(turtle({ home: null, fuel: 1 })), false);
  assert.equal(needsFuel(turtle({ home: null, fuel: 0 })), true);
});

test("totals name only what the turtle has done", () => {
  assert.equal(inWords({ moves: 0, dug: 0, placed: 0 }), "");
  assert.equal(inWords({ moves: 1, dug: 0, placed: 0 }), "1 move");
  assert.equal(
    inWords({ moves: 845, dug: 1312, placed: 1 }),
    "845 moves, 1,312 blocks dug, 1 block placed",
  );
});
