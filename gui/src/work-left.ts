import { offTheWall } from "./names.ts";
import { isIn, placesIn, type Region } from "./region.ts";
import type { SeenWorld, Sight } from "./seen-world.ts";
import { type Block, keyOf, type Position } from "./world.ts";

/** What a job or a goal is going to do. */
export type Preview = {
  /** Never the same for two that differ in anything. */
  id: string;
  /** The script or the goal. */
  name: string;
  arguments: Readonly<Record<string, unknown>>;
  /** The ID of the turtle that does the job, or null for a goal. */
  turtle: number | null;
  stage: "under way" | "later" | "not started";
  /** The bounds of what each job digs. */
  areas: readonly Region[];
  /** The bounds of what each job builds. */
  sites: readonly Region[];
  /** Where everything gets dug out, unless it's for later. */
  digs: readonly Region[];
  /** Which block goes where, unless it's for later. */
  blocks: readonly { position: Position; block: Block }[];
};

// What a turtle can move into, and turtles, which don't stay where they were seen.
const NOT_IN_THE_WAY =
  /^(minecraft:(water|lava)|computercraft:turtle_(normal|advanced))$/;

/** What a job still has to do, by what the turtles have seen. */
export class WorkLeft {
  readonly preview: Preview;

  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly planned: ReadonlyMap<string, Block>;
  // By what's done, since that's never more than the turtles have seen.
  private count: { done: Set<string>; all: number } | undefined;

  constructor(preview: Preview, seen: Pick<SeenWorld, "blockAt">) {
    this.preview = preview;
    this.seen = seen;
    this.planned = new Map(
      preview.blocks.map(({ position, block }) => [keyOf(position), block]),
    );
  }

  /** Whether a place among those to dig is still to be dug out. */
  isToDig(position: Position): boolean {
    // Where a block goes, that one being there says that it's done.
    return !this.plans(position) && isInTheWay(this.seen.blockAt(position));
  }

  /** Whether a turtle has seen a place open, so that its walls show. */
  isOpen(position: Position): boolean {
    return !isInTheWay(this.seen.blockAt(position));
  }

  /** The block that's still to be placed somewhere, if there is one. */
  blockFor(position: Position): Block | null {
    const block = this.planned.get(keyOf(position));
    const there = this.seen.blockAt(position);
    if (!block) return null;
    // One that came out on a wall counts too.
    const isThere = there && offTheWall(there.name) === offTheWall(block.name);
    return isThere ? null : block;
  }

  /** Whether a block is meant to go to a place, also if it's there already. */
  plans(position: Position): boolean {
    return this.planned.has(keyOf(position));
  }

  /** How much of it is done, from 0 to 1. */
  get shareDone(): number {
    this.count ??= this.countAll();
    const { done, all } = this.count;
    return all === 0 ? 1 : done.size / all;
  }

  changed(position: Position): void {
    if (!this.count || !this.holds(position)) return;
    const { done } = this.count;
    if (this.isLeft(position)) done.delete(keyOf(position));
    else done.add(keyOf(position));
  }

  private holds(position: Position): boolean {
    const { digs } = this.preview;
    return this.plans(position) || digs.some((dig) => isIn(dig, position));
  }

  private isLeft(position: Position): boolean {
    return this.blockFor(position) !== null || this.isToDig(position);
  }

  private countAll(): { done: Set<string>; all: number } {
    const count = { done: new Set<string>(), all: 0 };
    const add = (place: Position) => {
      count.all++;
      if (!this.isLeft(place)) count.done.add(keyOf(place));
    };
    for (const { position } of this.preview.blocks) add(position);
    const { digs } = this.preview;
    digs.forEach((region, i) => {
      const before = digs.slice(0, i);
      for (const place of placesIn(region)) {
        const isCounted = before.some((other) => isIn(other, place));
        if (!isCounted && !this.plans(place)) add(place);
      }
    });
    return count;
  }
}

function isInTheWay(sight: Sight): boolean {
  return sight !== null && !(sight && NOT_IN_THE_WAY.test(sight.name));
}
