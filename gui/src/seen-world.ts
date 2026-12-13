import { keyOf, type Position } from "./world.ts";

/** A block's ID, null for open space, or undefined where no turtle has looked. */
export type Sight = string | null | undefined;

/** What the turtles have seen at each position. */
export class SeenWorld {
  private readonly seen = new Map<string, string | null>();

  blockAt(position: Position): Sight {
    return this.seen.get(keyOf(position));
  }

  /** Returns whether this is news. */
  see(position: Position, block: string | null): boolean {
    if (this.blockAt(position) === block) return false;
    this.seen.set(keyOf(position), block);
    return true;
  }
}
