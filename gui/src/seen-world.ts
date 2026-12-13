import { keyOf, type Position, plus, SIDES } from "./world.ts";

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

  /** One bit for each of SIDES, set where the turtles have seen open space. */
  openSides(position: Position): number {
    let sides = 0;
    SIDES.forEach((side, i) => {
      if (this.blockAt(plus(position, side)) === null) sides |= 1 << i;
    });
    return sides;
  }
}
