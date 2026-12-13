import { type Block, keyOf, type Position } from "./world.ts";

/** A block, null for open space, or undefined where no turtle has looked. */
export type Sight = Block | null | undefined;

/** What the turtles have seen at each position. */
export class SeenWorld {
  private readonly seen = new Map<string, Block | null>();

  blockAt(position: Position): Sight {
    return this.seen.get(keyOf(position));
  }

  /** Returns whether this is news. */
  see(position: Position, block: Block | null): boolean {
    if (isSame(this.blockAt(position), block)) return false;
    this.seen.set(keyOf(position), block);
    return true;
  }
}

function isSame(a: Sight, b: Sight): boolean {
  if (!a || !b) return a === b;
  const properties = Object.keys({ ...a.state, ...b.state });
  return (
    a.name === b.name &&
    properties.every((name) => a.state[name] === b.state[name])
  );
}
