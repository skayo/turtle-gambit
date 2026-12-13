import type {
  Command,
  Control,
  Job,
  Stack,
  Totals,
  Turtle,
  Update,
} from "./turtle.ts";
import type { Block, Facing, Position } from "./world.ts";

const RETRY_MS = 2000;
const LONGEST_WAIT_MS = 5000;
const AIR = "minecraft:air";

/** What the control server sends, in its own words. */
export type Told = {
  turtles: readonly ToldTurtle[];
  blocks: readonly {
    name: string;
    state: Block["state"];
    places: readonly (readonly [x: number, y: number, z: number])[];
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
  job: Job | null;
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

/** Hears from the control server everything it knows, and then each change. */
export function follow(receive: (update: Update) => void): void {
  const turtles = new OneTurtle();
  const server = new EventSource("/live");
  const hear = (event: MessageEvent<string>) => {
    for (const update of turtles.updatesFrom(JSON.parse(event.data))) {
      receive(update);
    }
  };
  server.addEventListener("everything", (event) => {
    receive({ kind: "start" });
    hear(event);
  });
  server.addEventListener("changes", hear);
  server.addEventListener("error", () => {
    receive({ kind: "lost" });
    // The browser tries again by itself, unless something else answered.
    if (server.readyState !== EventSource.CLOSED) return;
    setTimeout(() => follow(receive), RETRY_MS);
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

/** Picks the turtle to show, which is the first one that has a position. */
export class OneTurtle {
  private id: number | undefined;

  *updatesFrom({ turtles, blocks }: Told): Generator<Update> {
    for (const { name, state, places } of blocks) {
      const block = name === AIR ? null : { name, state };
      for (const [x, y, z] of places) {
        yield { kind: "block", position: { x, y, z }, block };
      }
    }
    for (const turtle of turtles) {
      if (this.id === undefined && turtle.position) this.id = turtle.id;
      if (this.id === undefined) yield { kind: "unplaced", id: turtle.id };
      if (turtle.id !== this.id || !turtle.position) continue;
      for (const command of turtle.commands) {
        yield { kind: "command", command: commandFrom(command) };
      }
      yield { kind: "turtle", turtle: turtleFrom(turtle, turtle.position) };
    }
  }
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
    lastSeen: new Date(told.last_seen * 1000),
    stopped: told.stopped,
    job: told.job,
    slots: Array.from({ length: 16 }, (_, i) => told.slots[i] ?? null),
    selectedSlot: told.selected,
    isAdvanced: advanced,
    upgrades: { left, right },
    totals: told.totals,
  };
}

function commandFrom(told: ToldTurtle["commands"][number]): Command {
  return {
    id: told.id,
    sent: new Date(told.sent * 1000),
    action: told.action,
    arguments: told.arguments,
    returned: told.result?.returned ?? null,
    failure: told.failure ?? told.result?.error ?? null,
  };
}
