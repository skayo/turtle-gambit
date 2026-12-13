import assert from "node:assert/strict";
import { test } from "node:test";
import { Deeds } from "./deeds.ts";
import type { Command } from "./turtle.ts";

function command(action: string, came: Partial<Command> = {}): Command {
  const done = { id: 1, arguments: [], returned: [true], failure: null };
  return { ...done, action, ...came };
}

function after(...actions: string[]): Deeds {
  const deeds = new Deeds();
  for (const action of actions) deeds.add(command(action));
  return deeds;
}

function linesOf(deeds: Deeds): string[] {
  return deeds
    .newestFirst(50)
    .map(({ deeds, times }) =>
      [deeds.map(({ text }) => text).join(", "), times].join(" x"),
    );
}

const tunnel = (length: number) =>
  Array.from({ length }, () => ["dig", "forward"]).flat();

test("the same thing over and over is one line", () => {
  assert.deepEqual(linesOf(after("up", "up", "up")), ["up x3"]);
});

test("a tunnel is one line", () => {
  assert.deepEqual(linesOf(after("turnLeft", ...tunnel(24), "turnRight")), [
    "turnRight x1",
    "dig, forward x24",
    "turnLeft x1",
  ]);
});

test("a tunnel keeps its line while the next block is half done", () => {
  const halfDone = after(...tunnel(3), "dig");
  assert.deepEqual(linesOf(halfDone), ["dig, forward x3"]);
  assert.equal(halfDone.latest, 0);

  const done = after(...tunnel(3));
  assert.deepEqual(linesOf(done), ["dig, forward x3"]);
  assert.equal(done.latest, 1);
});

test("a round that breaks off leaves nothing out", () => {
  assert.deepEqual(linesOf(after(...tunnel(3), "dig", "up")), [
    "up x1",
    "dig x1",
    "dig, forward x3",
  ]);
  assert.deepEqual(linesOf(after(...tunnel(3), "dig", "dig")), [
    "dig x2",
    "dig, forward x3",
  ]);
});

test("a round can hold four things and no more", () => {
  const four = ["dig", "forward", "digUp", "digDown"];
  assert.deepEqual(linesOf(after(...four, ...four)), [
    "dig, forward, digUp, digDown x2",
  ]);

  const five = [...four, "up"];
  assert.equal(linesOf(after(...five, ...five)).length, 10);
});

test("a tunnel longer than what is kept still counts every block", () => {
  assert.deepEqual(linesOf(after(...tunnel(5000))), ["dig, forward x5000"]);
});

test("only so many lines are kept, however the rounds break off", () => {
  const deeds = new Deeds();
  for (let i = 0; i < 100; i++) {
    for (const action of [...tunnel(2), "dig", `select ${i}`]) {
      deeds.add(command(action));
    }
  }

  assert.equal(deeds.newestFirst(1000).length, 50);
});

test("looking around is left out", () => {
  const looks = ["inspect", "inspectUp", "inspectDown"];
  assert.deepEqual(linesOf(after("up", ...looks, "up", ...looks)), ["up x2"]);
});

test("a deed says what came of it", () => {
  const deedFrom = (came: Partial<Command>) => {
    const deeds = new Deeds();
    deeds.add(command("act", came));
    return deeds.newestFirst(1)[0]?.deeds[0];
  };
  const worked = (text: string) => ({ text, failed: false });
  const failed = (text: string) => ({ text, failed: true });

  assert.deepEqual(deedFrom({ returned: [true] }), worked("act"));
  assert.deepEqual(deedFrom({ returned: [] }), worked("act"));
  assert.deepEqual(deedFrom({ returned: [false] }), worked("act: false"));
  assert.deepEqual(deedFrom({ returned: [4812] }), worked("act: 4812"));
  assert.deepEqual(deedFrom({ arguments: [5] }), worked("act 5"));
  assert.deepEqual(deedFrom({ returned: null }), worked("act: no answer yet"));
  assert.deepEqual(
    deedFrom({ returned: [false, "Movement obstructed"] }),
    failed("act: Movement obstructed"),
  );
  assert.deepEqual(
    deedFrom({ returned: null, failure: "no answer within 30 seconds" }),
    failed("act: no answer within 30 seconds"),
  );
});

test("a failure stands apart from the same thing working", () => {
  const deeds = after("forward", "forward");
  deeds.add(command("forward", { returned: [false, "Movement obstructed"] }));
  deeds.add(command("forward"));

  assert.deepEqual(linesOf(deeds), [
    "forward x1",
    "forward: Movement obstructed x1",
    "forward x2",
  ]);
});

test("totals count what worked, however long ago", () => {
  const deeds = after(...tunnel(5000), "up", "digUp", "place", "turnLeft");
  deeds.add(command("forward", { returned: [false, "Movement obstructed"] }));
  deeds.add(command("dig", { returned: null, failure: "offline" }));

  assert.deepEqual(deeds.totals, { moves: 5001, dug: 5001, placed: 1 });
});
