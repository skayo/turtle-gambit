import { boundsOf } from "../region.ts";
import type { Job, Stack, Totals, Turtle, Update } from "../turtle.ts";
import type { Preview } from "../work-left.ts";
import {
  AHEAD,
  type Block,
  DOWN,
  type Facing,
  keyOf,
  type Position,
  plus,
  turnedRight,
  UP,
} from "../world.ts";
import { rockAt } from "./rock.ts";

export type Step = { ticks: number; updates: Update[] };

/** A turtle at its home, and the time there. */
export type Miner = { id: number; home: Position; clock: () => Date };

const BRANCH_LENGTH = 24;
const BRANCH_SPACING = 3;
const BRANCH_PAIRS = 16;
const SCAN_RADIUS = 8;
const STACK_SIZE = 64;

export const JOB: Job = {
  script: "strip_mine",
  arguments: { y: 26 },
  state: "running",
  problem: null,
};

const LEFT_IN_PLACE = /redstone|lapis|lead/;

const STATES: Record<string, Block["state"]> = {
  "minecraft:chest": { facing: "north", type: "single", waterlogged: false },
  "minecraft:deepslate": { axis: "y" },
  "minecraft:deepslate_redstone_ore": { lit: false },
  "minecraft:lava": { level: 0 },
};

const DROPS: Record<string, Stack> = {
  "minecraft:deepslate": { name: "minecraft:cobbled_deepslate", count: 1 },
  "minecraft:deepslate_iron_ore": { name: "minecraft:raw_iron", count: 1 },
  "minecraft:deepslate_gold_ore": { name: "minecraft:raw_gold", count: 1 },
  "minecraft:deepslate_diamond_ore": { name: "minecraft:diamond", count: 1 },
  "minecraft:deepslate_lapis_ore": { name: "minecraft:lapis_lazuli", count: 6 },
  "minecraft:deepslate_redstone_ore": { name: "minecraft:redstone", count: 4 },
  "alltheores:deepslate_osmium_ore": {
    name: "alltheores:raw_osmium",
    count: 1,
  },
  "alltheores:deepslate_lead_ore": { name: "alltheores:raw_lead", count: 1 },
  "alltheores:deepslate_uranium_ore": {
    name: "alltheores:raw_uranium",
    count: 1,
  },
};

/** What the control server would tell of the work ahead when the turtle begins. */
export function workOf({ id, home }: Miner): Preview {
  const reach = { x: BRANCH_LENGTH, y: 0, z: 0 };
  const end = { ...home, z: home.z - BRANCH_PAIRS * BRANCH_SPACING };
  const branches = Array.from({ length: BRANCH_PAIRS }, (_, pair) => {
    const middle = { ...home, z: home.z - (pair + 1) * BRANCH_SPACING };
    const low = { ...middle, x: middle.x - reach.x };
    return { low, high: plus(middle, reach) };
  });
  const digs = [{ low: end, high: plus(home, AHEAD.north) }, ...branches];
  return {
    id: `job ${id}`,
    name: JOB.script,
    arguments: JOB.arguments,
    turtle: id,
    stage: "under way",
    areas: [boundsOf(digs)].filter((area) => area !== undefined),
    sites: [],
    digs,
    blocks: [],
  };
}

/** What the control server would report while a turtle strip mines made up rock. */
export function* stripMine(miner: Miner, hasScanner: boolean): Generator<Step> {
  const turtle = new PretendTurtle(miner);
  yield turtle.inspect();
  yield turtle.turnRight();
  yield turtle.turnRight();

  for (let pair = 0; pair < BRANCH_PAIRS; pair++) {
    for (let i = 0; i < BRANCH_SPACING; i++) yield* turtle.tunnel();

    for (const turn of ["turnRight", "turnLeft"] as const) {
      yield turtle[turn]();
      for (let i = 0; i < BRANCH_LENGTH; i++) {
        if (hasScanner && i % SCAN_RADIUS === 0) yield turtle.scan();
        yield* turtle.tunnel();
      }
      yield turtle.turnRight();
      yield turtle.turnRight();
      for (let i = 0; i < BRANCH_LENGTH; i++) {
        yield turtle.forward({ look: false });
      }
      yield turtle[turn]();
    }
  }
  yield turtle.finish();
}

class PretendTurtle {
  private readonly dug = new Set<string>();
  private readonly slots: (Stack | null)[] = Array(16).fill(null);
  private position: Position;
  private facing: Facing = "south";
  private fuel = 3000;
  private isDone = false;
  private readonly totals: Totals = { moves: 0, dug: 0, placed: 0 };
  private commandsDone = 0;
  private readonly miner: Miner;
  private readonly chest: Position;

  constructor(miner: Miner) {
    this.miner = miner;
    this.position = miner.home;
    this.chest = plus(miner.home, AHEAD.south);
    this.dug.add(keyOf(miner.home));
    this.slots[15] = { name: "minecraft:coal", count: 37 };
  }

  inspect(): Step {
    const ahead = plus(this.position, AHEAD[this.facing]);
    return this.step(1, [this.sight(ahead), this.did("inspect")]);
  }

  turnRight(): Step {
    this.facing = turnedRight(this.facing, 1);
    return this.actAndLook("turnRight", [AHEAD[this.facing]]);
  }

  turnLeft(): Step {
    this.facing = turnedRight(this.facing, 3);
    return this.actAndLook("turnLeft", [AHEAD[this.facing]]);
  }

  forward({ look }: { look: boolean }): Step {
    this.position = plus(this.position, AHEAD[this.facing]);
    this.fuel--;
    this.totals.moves++;
    const sides = look ? [AHEAD[this.facing], UP, DOWN] : [];
    return this.actAndLook("forward", sides);
  }

  scan(): Step {
    const updates: Update[] = [this.did("scanBlocks", [SCAN_RADIUS])];
    const reach = Array.from(
      { length: SCAN_RADIUS * 2 + 1 },
      (_, i) => i - SCAN_RADIUS,
    );
    for (const x of reach)
      for (const y of reach)
        for (const z of reach)
          updates.push(this.sight(plus(this.position, { x, y, z })));
    return this.step(1, updates);
  }

  *tunnel(): Generator<Step> {
    const front = plus(this.position, AHEAD[this.facing]);
    if (this.blockAt(front)) yield this.dig("dig", front);
    else if (front.x % 9 === 0) yield this.bumpIntoSomething();
    yield this.forward({ look: true });

    const overhead = plus(this.position, UP);
    const underfoot = plus(this.position, DOWN);
    if (this.isWanted(overhead)) yield this.dig("digUp", overhead);
    if (this.isWanted(underfoot)) yield this.dig("digDown", underfoot);
  }

  finish(): Step {
    this.isDone = true;
    return this.step(0, []);
  }

  // A turtle looks once it has moved, and answers only then.
  private actAndLook(action: string, sides: Position[]): Step {
    const cells = [this.position, ...sides.map((s) => plus(this.position, s))];
    const sights = cells.map((cell) => this.sight(cell));
    return this.step(8 + sides.length, [...sights, this.did(action)]);
  }

  private bumpIntoSomething(): Step {
    const obstructed = this.did("forward", [], [false, "Movement obstructed"]);
    return this.step(8, [obstructed]);
  }

  private dig(action: string, position: Position): Step {
    const block = this.blockAt(position);
    if (block) this.stow(DROPS[block] ?? { name: block, count: 1 });
    this.dug.add(keyOf(position));
    this.totals.dug++;
    return this.step(8, [this.sight(position), this.did(action)]);
  }

  private stow({ name, count }: Stack): void {
    const started = this.slots.findIndex(
      (stack) => stack?.name === name && stack.count + count <= STACK_SIZE,
    );
    const slot = started === -1 ? this.slots.indexOf(null) : started;
    if (slot === -1) return;
    this.slots[slot] = { name, count: (this.slots[slot]?.count ?? 0) + count };
  }

  private isWanted(position: Position): boolean {
    const block = this.blockAt(position);
    return block?.endsWith("_ore") === true && !LEFT_IN_PLACE.test(block);
  }

  private blockAt(position: Position): string | null {
    if (keyOf(position) === keyOf(this.chest)) return "minecraft:chest";
    return this.dug.has(keyOf(position)) ? null : rockAt(position);
  }

  private step(ticks: number, updates: Update[]): Step {
    return {
      ticks,
      updates: [{ kind: "turtle", turtle: this.state() }, ...updates],
    };
  }

  private sight(position: Position): Update {
    const name = this.blockAt(position);
    const block = name ? { name, state: STATES[name] ?? {} } : null;
    return { kind: "block", position, block };
  }

  private did(
    action: string,
    args: unknown[] = [],
    returned: unknown[] = [true],
  ): Update {
    const id = ++this.commandsDone;
    const sent = this.miner.clock();
    return {
      kind: "command",
      by: this.miner.id,
      command: { id, sent, action, arguments: args, returned, failure: null },
    };
  }

  private state(): Turtle {
    const { position, facing, fuel, slots, totals } = this;
    const { id, home } = this.miner;
    return {
      id,
      position,
      facing,
      home,
      fuel,
      online: true,
      lastSeen: new Date(),
      stopped: false,
      parked: false,
      job: this.isDone ? null : JOB,
      idleSince: null,
      slots: [...slots],
      selectedSlot: 1,
      isAdvanced: false,
      upgrades: { left: "minecraft:diamond_pickaxe", right: null },
      totals: { ...totals },
    };
  }
}
