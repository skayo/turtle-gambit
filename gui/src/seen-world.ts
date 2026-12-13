import { keyOf, type Position, plus, SIDES } from "./world.ts";

/** What the turtles have seen at each position: a block, or open space. */
export class SeenWorld {
  private readonly seen = new Map<string, string | null>();

  /** Returns whether this is news. */
  see(position: Position, block: string | null): boolean {
    const key = keyOf(position);
    if (this.seen.get(key) === block) return false;
    this.seen.set(key, block);
    return true;
  }

  /** One bit for each of SIDES, set where the turtles have seen open space. */
  openSides(position: Position): number {
    let sides = 0;
    SIDES.forEach((side, i) => {
      if (this.seen.get(keyOf(plus(position, side))) === null) sides |= 1 << i;
    });
    return sides;
  }
}
