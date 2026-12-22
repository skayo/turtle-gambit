import type { Answer, SendAnswer } from "./answer.ts";
import type { Area } from "./map-view/base-edge.ts";
import {
  type EndedGoal,
  type EndedJob,
  newsOfGoal,
  newsOfJob,
} from "./news.ts";
import type { Region } from "./region.ts";
import type { SendRequest } from "./request.ts";
import type { Build, Stock, Storage } from "./stock.ts";
import type {
  Command,
  Control,
  Job,
  Stack,
  Totals,
  Turtle,
  Update,
} from "./turtle.ts";
import { calledBy } from "./words.ts";
import type { Preview } from "./work-left.ts";
import type { Block, Facing, Position } from "./world.ts";

const RETRY_MS = 2000;
const LONGEST_WAIT_MS = 5000;
const AIR = "minecraft:air";

type ToldPlace = readonly [x: number, y: number, z: number];
type ToldBox = readonly [low: ToldPlace, high: ToldPlace];
type ToldBlocks = readonly {
  name: string;
  state: Block["state"];
  places: readonly ToldPlace[];
}[];

/** What the control server sends, in its own words. */
export type Told = {
  turtles: readonly ToldTurtle[];
  blocks: ToldBlocks;
  ended: {
    jobs: readonly (Omit<EndedJob, "ended"> & { ended: number })[];
    goals: readonly (Omit<EndedGoal, "ended"> & { ended: number })[];
  };
  /** Left out unless they changed. */
  previews?: readonly (Pick<
    Preview,
    "id" | "name" | "arguments" | "turtle" | "stage"
  > & {
    areas: readonly ToldBox[];
    sites: readonly ToldBox[];
    digs: readonly ToldBox[];
    blocks: ToldBlocks;
  })[];
  /** Left out unless they changed. */
  answers?: readonly Answer[];
  /** Left out unless they changed. */
  requests?: readonly {
    id: number;
    place: ToldPlace;
    block: string | null;
    text: string;
    heard: boolean;
  }[];
};

type ToldTurtle = {
  id: number;
  position: (Position & { facing: Facing }) | null;
  home: Position | null;
  fuel: number;
  online: boolean;
  last_seen: number;
  stopped: boolean;
  parked: boolean;
  job: Job | null;
  idle_since: number | null;
  /** None until the turtle has first answered. */
  slots: readonly (Stack | null)[];
  selected: number;
  equipment: { left: string | null; right: string | null; advanced: boolean };
  totals: Totals;
  commands: readonly {
    id: number;
    action: string;
    arguments: readonly unknown[];
    sent: number;
    result: { returned?: readonly unknown[]; error?: string } | null;
    failure: string | null;
  }[];
};

type Receive = (update: Update) => void;

/**
 * Hears from the control server everything it knows, and then each change. What
 * comes before there's someone to receive it waits.
 */
export function follow(receiver: Promise<Receive>): void {
  const server = new WebSocket(`ws://${location.host}/live`);
  let isFirst = true;
  server.addEventListener("open", async () => {
    (await receiver)({ kind: "loading" });
  });
  server.addEventListener("message", async (message: MessageEvent<string>) => {
    const receive = await receiver;
    if (isFirst) receive({ kind: "start" });
    const updates = updatesFrom(JSON.parse(message.data), isFirst);
    isFirst = false;
    for (const update of updates) receive(update);
  });
  server.addEventListener("close", async () => {
    (await receiver)({ kind: "lost" });
    setTimeout(() => follow(receiver), RETRY_MS);
  });
}

/** Returns once the control server has done it, or throws. */
export async function send(control: Control, id: number): Promise<void> {
  const answer = await fetch(`/turtles/${id}/${control}`, {
    method: "POST",
    signal: AbortSignal.timeout(LONGEST_WAIT_MS),
  });
  if (!answer.ok) throw new Error(`The answer was ${answer.status}`);
}

export const sendAnswer: SendAnswer = async (answer) => {
  const told = await fetch("/answers", {
    method: "POST",
    body: JSON.stringify(answer),
    signal: AbortSignal.timeout(LONGEST_WAIT_MS),
  });
  if (told.status === 409) return told.text();
  if (!told.ok) throw new Error(`The answer was ${told.status}`);
  return undefined;
};

/** Returns once the control server keeps it, or throws. */
export const sendRequest: SendRequest = async ({ x, y, z }, text) => {
  const answer = await fetch("/requests", {
    method: "POST",
    body: JSON.stringify({ place: [x, y, z], text }),
    signal: AbortSignal.timeout(LONGEST_WAIT_MS),
  });
  if (!answer.ok) throw new Error(`The answer was ${answer.status}`);
};

type ToldStock = Omit<Stock, "counted"> & { counted: number };

type ToldStorage = {
  now: ToldStock | null;
  before: ToldStock | null;
  builds: readonly {
    id: string;
    name: string;
    arguments: Job["arguments"];
    needed: Build["needed"];
    to_gather: Build["toGather"];
  }[];
};

/**
 * What the storage held at the last count, and at the last one before a time,
 * with what each build on the map still takes.
 */
export async function askStorage(since: Date): Promise<Storage> {
  const answer = await fetch(`/storage?since=${since.getTime() / 1000}`, {
    signal: AbortSignal.timeout(LONGEST_WAIT_MS),
  });
  const { now, before, builds }: ToldStorage = await answer.json();
  const read = (stock: ToldStock | null) =>
    stock && { ...stock, counted: dateOf(stock.counted) };
  return {
    now: read(now),
    before: read(before),
    builds: builds.map(({ id, name, arguments: given, needed, to_gather }) => ({
      id,
      name: calledBy({ script: name, arguments: given }),
      needed,
      toGather: to_gather,
    })),
  };
}

/** What the whole base is meant to stay between, if someone wrote that down. */
export async function askBase(): Promise<Area | undefined> {
  const answer = await fetch("/base", {
    signal: AbortSignal.timeout(LONGEST_WAIT_MS),
  });
  if (!answer.ok) throw new Error(await answer.text());
  const { area }: { area: Area | null } = await answer.json();
  return area ?? undefined;
}

/** The first time, what ended isn't new, since it's all of a day. */
export function* updatesFrom(
  { turtles, blocks, ended, previews, answers, requests }: Told,
  isFirst = false,
): Generator<Update> {
  for (const { name, state, places } of blocks) {
    const block = name === AIR ? null : { name, state };
    for (const place of places) {
      yield { kind: "block", position: placeFrom(place), block };
    }
  }
  for (const turtle of turtles) {
    const { id, position, commands } = turtle;
    for (const command of commands) {
      yield { kind: "command", by: id, command: commandFrom(command) };
    }
    yield position
      ? { kind: "turtle", turtle: turtleFrom(turtle, position) }
      : { kind: "unplaced", id };
  }
  const news = [
    ...ended.jobs.map((job) => newsOfJob({ ...job, ended: dateOf(job.ended) })),
    ...ended.goals.map((goal) =>
      newsOfGoal({ ...goal, ended: dateOf(goal.ended) }),
    ),
  ];
  if (news.length > 0) {
    news.sort((a, b) => a.at.getTime() - b.at.getTime());
    yield { kind: "news", news, areNew: !isFirst };
  }
  if (previews) {
    yield {
      kind: "previews",
      previews: previews.map(({ areas, sites, digs, blocks, ...preview }) => ({
        ...preview,
        areas: areas.map(regionFrom),
        sites: sites.map(regionFrom),
        digs: digs.map(regionFrom),
        blocks: blocks.flatMap(({ name, state, places }) => {
          const block = { name, state };
          return places.map((place) => ({ position: placeFrom(place), block }));
        }),
      })),
    };
  }
  if (answers) yield { kind: "answers", answers };
  if (requests) {
    yield {
      kind: "requests",
      requests: requests.map(({ place, ...request }) => ({
        ...request,
        position: placeFrom(place),
      })),
    };
  }
}

function regionFrom([low, high]: ToldBox): Region {
  return { low: placeFrom(low), high: placeFrom(high) };
}

function placeFrom([x, y, z]: ToldPlace): Position {
  return { x, y, z };
}

function turtleFrom(
  told: ToldTurtle,
  { facing, ...position }: Position & { facing: Facing },
): Turtle {
  const { left, right, advanced } = told.equipment;
  return {
    id: told.id,
    position,
    facing,
    home: told.home,
    fuel: told.fuel,
    online: told.online,
    lastSeen: dateOf(told.last_seen),
    stopped: told.stopped,
    parked: told.parked,
    job: told.job,
    idleSince: told.idle_since === null ? null : dateOf(told.idle_since),
    slots: Array.from({ length: 16 }, (_, i) => told.slots[i] ?? null),
    selectedSlot: told.selected,
    isAdvanced: advanced,
    upgrades: { left, right },
    totals: told.totals,
  };
}

/** The control server counts in seconds. */
function dateOf(seconds: number): Date {
  return new Date(seconds * 1000);
}

function commandFrom(told: ToldTurtle["commands"][number]): Command {
  return {
    id: told.id,
    sent: dateOf(told.sent),
    action: told.action,
    arguments: told.arguments,
    returned: told.result?.returned ?? null,
    failure: told.failure ?? told.result?.error ?? null,
  };
}
