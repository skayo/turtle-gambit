import assert from "node:assert/strict";
import { test } from "node:test";
import { Deeds, inLines } from "./deeds.ts";
import type { Command } from "./turtle.ts";

const START = new Date("2026-12-13T06:06:00Z");

function command(action: string, came: Partial<Command> = {}): Command {
  const done = { arguments: [], returned: [true], failure: null };
  return { id: 1, sent: START, ...done, action, ...came };
}

function after(...actions: string[]): Deeds {
  const deeds = new Deeds();
  for (const action of actions) deeds.add(command(action));
  return deeds;
}

function linesOf({ rounds }: Deeds): string[] {
  return rounds.map(({ deeds, times }) =>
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
    "turnLeft x1",
    "dig, forward x24",
    "turnRight x1",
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
    "dig, forward x3",
    "dig x1",
    "up x1",
  ]);
  assert.deepEqual(linesOf(after(...tunnel(3), "dig", "dig")), [
    "dig, forward x3",
    "dig x2",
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

test("a line has the time when its first deed was sent", () => {
  const secondsOf = (...actions: string[]) => {
    const deeds = new Deeds();
    actions.forEach((action, i) => {
      deeds.add(command(action, { sent: new Date(+START + i * 1000) }));
    });
    return deeds.rounds.map(({ since }) => (+since - +START) / 1000);
  };

  assert.deepEqual(secondsOf("up", "up", "dig"), [0, 2]);
  assert.deepEqual(secondsOf("up", ...tunnel(3), "down"), [0, 1, 7]);
  assert.deepEqual(secondsOf(...tunnel(3), "dig", "up"), [0, 6, 7]);
});

test("only a line that has changed is a new one", () => {
  const deeds = after("turnLeft", "up", "up");
  const before = [...deeds.rounds];
  deeds.add(command("up"));

  const [turn, rise] = deeds.rounds;
  assert.equal(turn, before[0]);
  assert.notEqual(rise, before[1]);
});

test("only so many lines are kept, however the rounds break off", () => {
  const deeds = new Deeds();
  for (let i = 0; i < 1000; i++) {
    for (const action of [...tunnel(2), "dig", `select ${i}`]) {
      deeds.add(command(action));
    }
  }

  assert.equal(deeds.rounds.length, 2000);
});

test("looking around is left out", () => {
  const looks = ["inspect", "inspectUp", "inspectDown"];
  assert.deepEqual(linesOf(after("up", ...looks, "up", ...looks)), ["up x2"]);
});

test("a deed says what came of it", () => {
  const deedFrom = (came: Partial<Command>) => {
    const deeds = new Deeds();
    deeds.add(command("act", came));
    return deeds.rounds[0]?.deeds[0];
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

test("a long answer is cut, and the reason for a failure is whole", () => {
  const long = "a".repeat(500);
  const textFrom = (returned: unknown[]) => {
    const deeds = new Deeds();
    deeds.add(command("act", { returned }));
    return deeds.rounds[0]?.deeds[0]?.text;
  };

  assert.equal(textFrom([long]), `act: ${"a".repeat(60)}...`);
  assert.equal(textFrom([false, long]), `act: ${long}`);
});

test("a round of several deeds and a failure each have a line", () => {
  const deeds = after("up", "up", "down", ...tunnel(2), "up", "down");
  deeds.add(command("dig", { returned: [false, "Nothing to dig here"] }));
  deeds.add(command("up"));

  const lines = inLines(deeds.rounds).map((line) =>
    line.map(({ deeds }) => deeds.map(({ text }) => text)),
  );
  assert.deepEqual(lines, [
    [["up"], ["down"]],
    [["dig", "forward"]],
    [["up"], ["down"]],
    [["dig: Nothing to dig here"]],
    [["up"]],
  ]);
});

test("a failure stands apart from the same thing working", () => {
  const deeds = after("forward", "forward");
  deeds.add(command("forward", { returned: [false, "Movement obstructed"] }));
  deeds.add(command("forward"));

  assert.deepEqual(linesOf(deeds), [
    "forward x2",
    "forward: Movement obstructed x1",
    "forward x1",
  ]);
});
