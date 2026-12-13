import assert from "node:assert/strict";
import { test } from "node:test";
import { OneTurtle, send, type Told } from "./live.ts";

type ToldTurtle = Told["turtles"][number];

function told(id: number, state: Partial<ToldTurtle> = {}): ToldTurtle {
  return {
    id,
    position: { x: 8, y: 64, z: -12, facing: "west" },
    home: null,
    fuel: 2232,
    online: true,
    last_seen: 1797138000,
    stopped: false,
    parked: true,
    job: null,
    slots: [],
    selected: 2,
    equipment: { left: null, right: "minecraft:chest", advanced: true },
    totals: { moves: 4, dug: 5, placed: 6 },
    commands: [],
    ...state,
  };
}

const updatesFrom = (news: Partial<Told>, shown = new OneTurtle()) => [
  ...shown.updatesFrom({ turtles: [], blocks: [], ...news }),
];

test("a turtle is shown as the control server knows it", () => {
  const [update] = updatesFrom({ turtles: [told(5)] });

  assert.deepEqual(update, {
    kind: "turtle",
    turtle: {
      id: 5,
      position: { x: 8, y: 64, z: -12 },
      facing: "west",
      home: null,
      fuel: 2232,
      online: true,
      lastSeen: new Date("2026-12-13T05:00:00Z"),
      stopped: false,
      parked: true,
      job: null,
      slots: Array(16).fill(null),
      selectedSlot: 2,
      isAdvanced: true,
      upgrades: { left: null, right: "minecraft:chest" },
      totals: { moves: 4, dug: 5, placed: 6 },
    },
  });
});

test("air is open space", () => {
  const blocks = [
    { name: "minecraft:air", state: {}, places: [[1, 2, 3]] },
    { name: "minecraft:oak_log", state: { axis: "x" }, places: [[4, 5, 6]] },
  ] as const;

  assert.deepEqual(updatesFrom({ blocks }), [
    { kind: "block", position: { x: 1, y: 2, z: 3 }, block: null },
    {
      kind: "block",
      position: { x: 4, y: 5, z: 6 },
      block: { name: "minecraft:oak_log", state: { axis: "x" } },
    },
  ]);
});

test("a command tells what came of it, however it failed", () => {
  const command = { id: 1, action: "select", arguments: [99], sent: 0 };
  const commands = [
    { ...command, result: { returned: [true] }, failure: null },
    { ...command, result: { error: "out of range" }, failure: null },
    { ...command, result: null, failure: "no answer" },
  ];

  const updates = updatesFrom({ turtles: [told(5, { commands })] });

  const came = updates.flatMap((update) =>
    update.kind === "command"
      ? [[update.command.returned, update.command.failure]]
      : [],
  );
  assert.deepEqual(came, [
    [[true], null],
    [null, "out of range"],
    [null, "no answer"],
  ]);
});

test("a command tells when it was sent", () => {
  const command = { id: 1, action: "up", arguments: [], sent: 1797138000.5 };
  const commands = [{ ...command, result: null, failure: "offline" }];

  const [update] = updatesFrom({ turtles: [told(5, { commands })] });

  assert.ok(update?.kind === "command");
  assert.deepEqual(update.command.sent, new Date("2026-12-13T05:00:00.500Z"));
});

test("the turtle's own news comes after its commands", () => {
  const command = { id: 1, action: "up", arguments: [], sent: 0 };
  const commands = [{ ...command, result: null, failure: "offline" }];

  const updates = updatesFrom({ turtles: [told(5, { commands })] });

  assert.deepEqual(
    updates.map(({ kind }) => kind),
    ["command", "turtle"],
  );
});

test("only the first turtle that knows where it is shows", () => {
  const shown = new OneTurtle();
  const kindsAndIds = (...turtles: ToldTurtle[]) =>
    updatesFrom({ turtles }, shown).map((update) => {
      if (update.kind === "turtle") return ["turtle", update.turtle.id];
      return [update.kind, "id" in update ? update.id : undefined];
    });

  const lost = told(3, { position: null });
  assert.deepEqual(kindsAndIds(lost), [["unplaced", 3]]);
  assert.deepEqual(kindsAndIds(lost, told(5), told(8)), [
    ["unplaced", 3],
    ["turtle", 5],
  ]);
  assert.deepEqual(kindsAndIds(told(8), lost), []);
  assert.deepEqual(kindsAndIds(told(5)), [["turtle", 5]]);
});

test("what the control server refuses fails", async ({ mock }) => {
  const answers = [204, 403].map((status) => new Response(null, { status }));
  const fetch = mock.method(globalThis, "fetch", async () => answers.shift());

  await send("stop", 5);
  const [address, options] = fetch.mock.calls[0]?.arguments ?? [];
  assert.deepEqual([address, options?.method], ["/turtles/5/stop", "POST"]);
  await assert.rejects(send("resume", 5), /403/);
});
