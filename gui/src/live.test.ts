import assert from "node:assert/strict";
import { test } from "node:test";
import {
  askStorage,
  send,
  sendAnswer,
  sendRequest,
  type Told,
  updatesFrom,
} from "./live.ts";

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
    idle_since: 1797138000,
    slots: [],
    selected: 2,
    equipment: { left: null, right: "minecraft:chest", advanced: true },
    totals: { moves: 4, dug: 5, placed: 6 },
    commands: [],
    ...state,
  };
}

const heardFrom = (news: Partial<Told>) => [
  ...updatesFrom({
    turtles: [],
    blocks: [],
    ended: { jobs: [], goals: [] },
    ...news,
  }),
];

test("a turtle is shown as the control server knows it", () => {
  const [update] = heardFrom({ turtles: [told(5)] });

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
      idleSince: new Date("2026-12-13T05:00:00Z"),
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

  assert.deepEqual(heardFrom({ blocks }), [
    { kind: "block", position: { x: 1, y: 2, z: 3 }, block: null },
    {
      kind: "block",
      position: { x: 4, y: 5, z: 6 },
      block: { name: "minecraft:oak_log", state: { axis: "x" } },
    },
  ]);
});

test("jobs and goals that ended come as news, the earliest first", () => {
  const job = {
    turtle: 5,
    script: "survey",
    arguments: {},
    state: "done",
    problem: null,
    report: null,
  } as const;
  const jobs = [
    { ...job, ended: 1797138300 },
    { ...job, ended: 1797138000 },
  ];
  const goals = [{ name: "quarry", arguments: {}, ended: 1797138200 }];
  const [update] = heardFrom({ ended: { jobs, goals } });

  assert.equal(update?.kind, "news");
  assert.deepEqual(
    update.news.map(({ at, words }) => [at.getUTCMinutes(), words]),
    [
      [0, "Turtle 5 is done with survey"],
      [3, "The goal quarry is done"],
      [5, "Turtle 5 is done with survey"],
    ],
  );
});

test("the work ahead comes last, and only when it changed", () => {
  const lantern = { name: "minecraft:lantern", state: { hanging: true } };
  const previews: Told["previews"] = [
    {
      id: "job 3",
      name: "build",
      arguments: { plan: "house" },
      turtle: 5,
      stage: "under way",
      areas: [
        [
          [0, 2, 3],
          [9, 5, 6],
        ],
      ],
      digs: [
        [
          [1, 2, 3],
          [4, 5, 6],
        ],
      ],
      sites: [
        [
          [7, 8, 9],
          [7, 8, 10],
        ],
      ],
      blocks: [
        {
          ...lantern,
          places: [
            [7, 8, 9],
            [7, 8, 10],
          ],
        },
      ],
    },
  ];

  const updates = heardFrom({ turtles: [told(5)], previews });

  assert.deepEqual(
    updates.map(({ kind }) => kind),
    ["turtle", "previews"],
  );
  assert.deepEqual(updates[1], {
    kind: "previews",
    previews: [
      {
        id: "job 3",
        name: "build",
        arguments: { plan: "house" },
        turtle: 5,
        stage: "under way",
        areas: [{ low: { x: 0, y: 2, z: 3 }, high: { x: 9, y: 5, z: 6 } }],
        digs: [{ low: { x: 1, y: 2, z: 3 }, high: { x: 4, y: 5, z: 6 } }],
        sites: [{ low: { x: 7, y: 8, z: 9 }, high: { x: 7, y: 8, z: 10 } }],
        blocks: [
          { position: { x: 7, y: 8, z: 9 }, block: lantern },
          { position: { x: 7, y: 8, z: 10 }, block: lantern },
        ],
      },
    ],
  });
  assert.deepEqual(heardFrom({ previews: [] }), [
    { kind: "previews", previews: [] },
  ]);
  assert.deepEqual(heardFrom({}), []);
});

test("the answers come after the work that they're about", () => {
  const answers: Told["answers"] = [
    { preview: "not started a", verdict: null, note: "how long?", heard: true },
  ];

  assert.deepEqual(heardFrom({ answers, previews: [] }), [
    { kind: "previews", previews: [] },
    { kind: "answers", answers },
  ]);
  assert.deepEqual(heardFrom({ answers: [] }), [
    { kind: "answers", answers: [] },
  ]);
});

test("a request has its place, and a block only where one was seen", () => {
  const request = { id: 3, text: "too low", heard: false };
  const requests: Told["requests"] = [
    { ...request, place: [1, 64, -2], block: "minecraft:lava" },
    { ...request, place: [1, 90, -2], block: null },
  ];

  assert.deepEqual(heardFrom({ requests }), [
    {
      kind: "requests",
      requests: [
        {
          ...request,
          position: { x: 1, y: 64, z: -2 },
          block: "minecraft:lava",
        },
        { ...request, position: { x: 1, y: 90, z: -2 }, block: null },
      ],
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

  const updates = heardFrom({ turtles: [told(5, { commands })] });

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

  const [update] = heardFrom({ turtles: [told(5, { commands })] });

  assert.ok(update?.kind === "command");
  assert.deepEqual(update.command.sent, new Date("2026-12-13T05:00:00.500Z"));
});

test("the turtle's own news comes after its commands", () => {
  const command = { id: 1, action: "up", arguments: [], sent: 0 };
  const commands = [{ ...command, result: null, failure: "offline" }];

  const updates = heardFrom({ turtles: [told(5, { commands })] });

  assert.deepEqual(
    updates.map(({ kind }) => kind),
    ["command", "turtle"],
  );
});

test("every turtle is heard of, also one that has no position yet", () => {
  const command = { id: 1, action: "up", arguments: [], sent: 0 };
  const commands = [{ ...command, result: null, failure: "offline" }];
  const turtles = [
    told(3, { position: null, commands }),
    told(5),
    told(8, { commands }),
  ];

  const about = heardFrom({ turtles }).map((update) => {
    if (update.kind === "turtle") return ["turtle", update.turtle.id];
    if (update.kind === "command") return ["command", update.by];
    return [update.kind, "id" in update && update.id];
  });

  assert.deepEqual(about, [
    ["command", 3],
    ["unplaced", 3],
    ["turtle", 5],
    ["command", 8],
    ["turtle", 8],
  ]);
});

test("what the control server refuses fails", async ({ mock }) => {
  const answers = [204, 403].map((status) => new Response(null, { status }));
  const fetch = mock.method(globalThis, "fetch", async () => answers.shift());

  await send("stop", 5);
  const [address, options] = fetch.mock.calls[0]?.arguments ?? [];
  assert.deepEqual([address, options?.method], ["/turtles/5/stop", "POST"]);
  await assert.rejects(send("resume", 5), /403/);
});

test("a request is kept or lost", async ({ mock }) => {
  const told = [204, 500].map((status) => new Response(null, { status }));
  const fetch = mock.method(globalThis, "fetch", async () => told.shift());
  const position = { x: 1, y: 64, z: -2 };

  await sendRequest(position, "too low");
  const [address, options] = fetch.mock.calls[0]?.arguments ?? [];
  assert.deepEqual([address, options?.method], ["/requests", "POST"]);
  assert.deepEqual(JSON.parse(`${options?.body}`), {
    place: [1, 64, -2],
    text: "too low",
  });
  await assert.rejects(sendRequest(position, "too low"), /500/);
});

test("an answer is kept, refused with a reason, or lost", async ({ mock }) => {
  const told = [
    new Response(null, { status: 204 }),
    new Response("too late", { status: 409 }),
    new Response(null, { status: 500 }),
  ];
  const fetch = mock.method(globalThis, "fetch", async () => told.shift());
  const answer = {
    preview: "not started a",
    verdict: "accept",
    note: "with oak",
  } as const;

  assert.equal(await sendAnswer(answer), undefined);
  const [address, options] = fetch.mock.calls[0]?.arguments ?? [];
  assert.deepEqual([address, options?.method], ["/answers", "POST"]);
  assert.deepEqual(JSON.parse(`${options?.body}`), answer);
  assert.equal(await sendAnswer(answer), "too late");
  await assert.rejects(sendAnswer(answer), /500/);
});

test("what a build takes comes with the storage, by the name of its plan", async ({
  mock,
}) => {
  const stock = { counts: { "a:iron": 4 }, room: null, turtle: 5 };
  const told = {
    now: { ...stock, counted: 1797138000 },
    before: null,
    builds: [
      {
        id: "job 3",
        name: "build",
        arguments: { plan: "house" },
        needed: { "a:iron": 9 },
        to_gather: { "a:iron": 5 },
      },
    ],
  };
  const addresses: string[] = [];
  mock.method(globalThis, "fetch", async (address: string) => {
    addresses.push(address);
    return { json: async () => told };
  });

  assert.deepEqual(await askStorage(new Date(1797130000_500)), {
    now: { ...stock, counted: new Date("2026-12-13T05:00:00Z") },
    before: null,
    builds: [
      {
        id: "job 3",
        name: "build house",
        needed: { "a:iron": 9 },
        toGather: { "a:iron": 5 },
      },
    ],
  });
  assert.deepEqual(addresses, ["/storage?since=1797130000.5"]);
});
