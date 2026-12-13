import type { Stack, Turtle, Update } from "../turtle.ts";
import {
  AHEAD,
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

const HOME: Position = { x: 1200, y: -53, z: -870 };
const CHEST = plus(HOME, AHEAD.south);
const BRANCH_LENGTH = 24;
const BRANCH_SPACING = 3;
const BRANCH_PAIRS = 16;
const SCAN_RADIUS = 8;
const STACK_SIZE = 64;

const LEFT_IN_PLACE = /redstone|lapis|lead/;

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

/** What the control server would report while a turtle strip mines made up rock. */
export function* stripMine(hasScanner: boolean): Generator<Step> {
  const turtle = new PretendTurtle(HOME, "south");
  yield turtle.look();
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
      for (let i = 0; i < BRANCH_LENGTH; i++) yield turtle.forward();
      yield turtle[turn]();
    }
  }
  yield turtle.finish();
}

class PretendTurtle {
  private readonly dug = new Set<string>();
  private readonly slots: (Stack | null)[] = Array(16).fill(null);
  private position: Position;
  private facing: Facing;
  private fuel = 3000;
  private job: string | null = "Strip mine";
  private commandsDone = 0;

  constructor(position: Position, facing: Facing) {
    this.position = position;
    this.facing = facing;
    this.dug.add(keyOf(position));
    this.slots[15] = { name: "minecraft:coal", count: 37 };
  }

  turnRight(): Step {
    this.facing = turnedRight(this.facing, 1);
    return this.step(8, [this.did("turnRight")]);
  }

  turnLeft(): Step {
    this.facing = turnedRight(this.facing, 3);
    return this.step(8, [this.did("turnLeft")]);
  }

  forward(): Step {
    this.position = plus(this.position, AHEAD[this.facing]);
    this.fuel--;
    return this.step(8, [this.sight(this.position), this.did("forward")]);
  }

  look(): Step {
    const looks = [
      { action: "inspect", direction: AHEAD[this.facing] },
      { action: "inspectUp", direction: UP },
      { action: "inspectDown", direction: DOWN },
    ];
    const updates = looks.flatMap(({ action, direction }) => [
      this.sight(plus(this.position, direction)),
      this.did(action),
    ]);
    return this.step(3, updates);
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
    yield this.forward();
    yield this.look();

    const overhead = plus(this.position, UP);
    const underfoot = plus(this.position, DOWN);
    if (this.isWanted(overhead)) yield this.dig("digUp", overhead);
    if (this.isWanted(underfoot)) yield this.dig("digDown", underfoot);
  }

  finish(): Step {
    this.job = null;
    return this.step(0, []);
  }

  private bumpIntoSomething(): Step {
    const obstructed = this.did("forward", [], [false, "Movement obstructed"]);
    return this.step(8, [obstructed]);
  }

  private dig(action: string, position: Position): Step {
    const block = this.blockAt(position);
    if (block) this.stow(DROPS[block] ?? { name: block, count: 1 });
    this.dug.add(keyOf(position));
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
    if (keyOf(position) === keyOf(CHEST)) return "minecraft:chest";
    return this.dug.has(keyOf(position)) ? null : rockAt(position);
  }

  private step(ticks: number, updates: Update[]): Step {
    return {
      ticks,
      updates: [{ kind: "turtle", turtle: this.state() }, ...updates],
    };
  }

  private sight(position: Position): Update {
    return { kind: "block", position, block: this.blockAt(position) };
  }

  private did(
    action: string,
    args: unknown[] = [],
    returned: unknown[] = [true],
  ): Update {
    const id = ++this.commandsDone;
    return {
      kind: "command",
      command: { id, action, arguments: args, returned, failure: null },
    };
  }

  private state(): Turtle {
    const { position, facing, fuel, job, slots } = this;
    return {
      id: 1,
      position,
      facing,
      fuel,
      online: true,
      lastSeen: new Date(),
      stopped: false,
      job,
      slots: [...slots],
      selectedSlot: 1,
    };
  }
}
