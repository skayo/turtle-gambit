import assert from "node:assert/strict";
import { test } from "node:test";
import { Fleet } from "./fleet.ts";
import type { Command, Turtle } from "./turtle.ts";

const known = (id: number) => {
  return { kind: "turtle", turtle: { id } as Turtle } as const;
};

const did = (by: number, action: string) => {
  const command: Command = {
    id: 1,
    sent: new Date(),
    action,
    arguments: [],
    returned: [true],
    failure: null,
  };
  return { kind: "command", by, command } as const;
};

const deedsOf = (fleet: Fleet, id: number) =>
  fleet.deedsOf(id).rounds.flatMap(({ deeds }) => deeds.map((d) => d.text));

test("the turtles are in the order of their IDs", () => {
  const fleet = new Fleet();
  for (const id of [12, 5, 8]) fleet.hear(known(id));

  assert.deepEqual(
    fleet.turtles.map(({ id }) => id),
    [5, 8, 12],
  );
});

test("each turtle has deeds of its own", () => {
  const fleet = new Fleet();
  fleet.hear(did(5, "dig"));
  fleet.hear(did(8, "up"));
  fleet.hear(did(5, "forward"));

  assert.deepEqual(deedsOf(fleet, 5), ["dig", "forward"]);
  assert.deepEqual(deedsOf(fleet, 8), ["up"]);
});

test("deeds that are told again after a lost connection count once", () => {
  const fleet = new Fleet();
  const everything = [{ kind: "start" }, did(5, "dig"), known(5)] as const;
  for (const update of everything) fleet.hear(update);
  fleet.hear({ kind: "lost" });
  assert.equal(fleet.link, "lost");
  fleet.hear({ kind: "loading" });
  assert.equal(fleet.link, "loading");

  for (const update of everything) fleet.hear(update);

  assert.equal(fleet.link, "live");
  assert.deepEqual(deedsOf(fleet, 5), ["dig"]);
});

test("a turtle has no place until someone gives it one", () => {
  const fleet = new Fleet();

  fleet.hear({ kind: "unplaced", id: 8 });
  assert.deepEqual([fleet.unplaced, fleet.turtles], [[8], []]);

  fleet.hear(known(8));
  assert.deepEqual([fleet.unplaced, fleet.turtles.length], [[], 1]);
});
