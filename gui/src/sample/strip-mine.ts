import {
  AHEAD,
  DOWN,
  type Facing,
  keyOf,
  type Position,
  plus,
  UP,
  type Update,
} from "../world.ts";
import { rockAt } from "./rock.ts";

export type Step = { ticks: number; updates: Update[] };

const HOME: Position = { x: 1200, y: -53, z: -870 };
const CHEST = plus(HOME, AHEAD.south);
const BRANCH_LENGTH = 24;
const BRANCH_SPACING = 3;
const BRANCH_PAIRS = 16;
const SCAN_RADIUS = 8;

const CLOCKWISE: readonly Facing[] = ["north", "east", "south", "west"];
const LEFT_IN_PLACE = /redstone|lapis|lead/;

/** What a turtle would report while it strip mines the made up rock. */
export function* stripMine(hasScanner: boolean): Generator<Step> {
  const turtle = new PretendTurtle(HOME, "south");
  yield turtle.report();
  yield turtle.look();
  yield turtle.turn(2);

  for (let pair = 0; pair < BRANCH_PAIRS; pair++) {
    for (let i = 0; i < BRANCH_SPACING; i++) yield* turtle.tunnel();
    for (const side of [1, 3]) {
      yield turtle.turn(side);
      for (let i = 0; i < BRANCH_LENGTH; i++) {
        if (hasScanner && i % SCAN_RADIUS === 0) yield turtle.scan();
        yield* turtle.tunnel();
      }
      yield turtle.turn(2);
      for (let i = 0; i < BRANCH_LENGTH; i++) yield turtle.forward();
      yield turtle.turn(side);
    }
  }
}

class PretendTurtle {
  private readonly dug = new Set<string>();
  private position: Position;
  private facing: Facing;

  constructor(position: Position, facing: Facing) {
    this.position = position;
    this.facing = facing;
    this.dug.add(keyOf(position));
  }

  report(): Step {
    return { ticks: 0, updates: [this.state()] };
  }

  turn(quarters: number): Step {
    const index = CLOCKWISE.indexOf(this.facing) + quarters;
    this.facing = CLOCKWISE[index % CLOCKWISE.length] ?? this.facing;
    return { ticks: 8, updates: [this.state()] };
  }

  forward(): Step {
    this.position = plus(this.position, AHEAD[this.facing]);
    return { ticks: 8, updates: [this.state(), this.sight(this.position)] };
  }

  look(): Step {
    const directions = [AHEAD[this.facing], UP, DOWN];
    const updates = directions.map((direction) =>
      this.sight(plus(this.position, direction)),
    );
    return { ticks: 3, updates };
  }

  scan(): Step {
    const updates: Update[] = [];
    const reach = Array.from(
      { length: SCAN_RADIUS * 2 + 1 },
      (_, i) => i - SCAN_RADIUS,
    );
    for (const x of reach)
      for (const y of reach)
        for (const z of reach)
          updates.push(this.sight(plus(this.position, { x, y, z })));
    return { ticks: 1, updates };
  }

  *tunnel(): Generator<Step> {
    const front = plus(this.position, AHEAD[this.facing]);
    if (this.blockAt(front)) yield this.dig(front);
    yield this.forward();
    yield this.look();
    for (const direction of [UP, DOWN]) {
      const position = plus(this.position, direction);
      if (this.isWanted(this.blockAt(position))) yield this.dig(position);
    }
  }

  private dig(position: Position): Step {
    this.dug.add(keyOf(position));
    return { ticks: 8, updates: [this.sight(position)] };
  }

  private isWanted(block: string | null): boolean {
    return block?.endsWith("_ore") === true && !LEFT_IN_PLACE.test(block);
  }

  private blockAt(position: Position): string | null {
    if (keyOf(position) === keyOf(CHEST)) return "minecraft:chest";
    return this.dug.has(keyOf(position)) ? null : rockAt(position);
  }

  private sight(position: Position): Update {
    return { kind: "block", position, block: this.blockAt(position) };
  }

  private state(): Update {
    const { position, facing } = this;
    return { kind: "turtle", turtle: { name: "Turtle 1", position, facing } };
  }
}
