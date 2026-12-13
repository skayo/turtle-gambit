import { keyOf, type Position, plus, SIDES } from "./world.ts";

/** What the turtles have seen at each position. */
export class SeenWorld {
  private readonly seen = new Map<string, string | null>();

  /** A block's ID, null for open space, or undefined where no turtle has looked. */
  blockAt(position: Position): string | null | undefined {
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
