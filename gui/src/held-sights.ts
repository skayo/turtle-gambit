import type { Sight } from "./seen-world.ts";
import { keyOf, type Position } from "./world.ts";

export const HELD_MS = 2000;

type Held = { shown: Sight; goneSince: number | null };

/**
 * What to show on each side of a turtle. Something new shows at once, and
 * something gone stays for two seconds, since a turtle at work digs or passes a
 * block every second.
 */
export class HeldSights {
  private readonly sides = new Map<string, Held>();

  /** Whether anything is shown that's already gone. */
  get isHolding(): boolean {
    return [...this.sides.values()].some(({ goneSince }) => goneSince !== null);
  }

  on(side: Position, sight: Sight, now: number): Sight {
    const key = keyOf(side);
    const held = this.sides.get(key);
    if (held && tellsLess(sight, held.shown)) {
      held.goneSince ??= now;
      if (now - held.goneSince < HELD_MS) return held.shown;
    }
    this.sides.set(key, { shown: sight, goneSince: null });
    return sight;
  }

  forget(): void {
    this.sides.clear();
  }
}

function tellsLess(sight: Sight, than: Sight): boolean {
  return amountTold(sight) < amountTold(than);
}

function amountTold(sight: Sight): number {
  if (sight === undefined) return 0;
  return sight === null ? 1 : 2;
}
