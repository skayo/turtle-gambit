import { MathUtils } from "three";
import type { Box } from "./viewpoint.ts";

/** Where a name would be by itself, and how far up and down it may go. */
export type Home = { box: Box; highest: number; lowest: number };

type Name = Home & { id: number; shift: number; pushFromEdge: number };

const BETWEEN_PX = 8;
/** Once this much of two names is above each other, they push with full force. */
const PASSING_PX = 40;
/** How much lower a name has to be than the next one to trade places with it. */
const TRADING_PX = 16;
/** How much names give way to each other instead of leaving their turtles. */
const SOFTNESS = 0.1;
const ROUNDS = 20;

/**
 * Finds room for names that would cover each other. They push each other up and
 * down like springs, so each stays close to its turtle, and in a crowd they cover
 * each other a little instead. While turtles pass each other, all of that changes
 * gradually, except which name is above the other.
 */
export class NamesApart {
  /** Kept, or two names as high as each other would trade places all the time. */
  private fromTop: readonly number[] = [];

  /** Returns where each name goes, from the highest to the lowest. */
  place(homes: ReadonlyMap<number, Home>): ReadonlyMap<number, Box> {
    const names = this.inOrder(homes);
    const pairs = names.flatMap((upper, i) =>
      names.slice(i + 1).flatMap((lower) => {
        const share = shareAbove(upper.box, lower.box);
        // At first they hardly push, or they would leap apart when they meet.
        const softness = (2 + SOFTNESS) / share - 2;
        const missing = upper.box.bottom + BETWEEN_PX - lower.box.top;
        return share > 0 ? [{ upper, lower, softness, missing, push: 0 }] : [];
      }),
    );
    for (let round = 0; round < ROUNDS; round++) {
      for (const pair of pairs) {
        const { upper, lower, softness, push } = pair;
        const missing = pair.missing + upper.shift - lower.shift;
        const more = (missing - softness * push) / (2 + softness);
        const change = Math.max(more, -push); // they never pull
        pair.push += change;
        upper.shift -= change;
        lower.shift += change;
      }
      for (const name of names) pushFromEdges(name);
    }
    return new Map(
      names.map(({ id, box, shift }) => {
        const top = Math.round(box.top + shift);
        return [id, { ...box, top, bottom: top + box.bottom - box.top }];
      }),
    );
  }

  private inOrder(homes: ReadonlyMap<number, Home>): Name[] {
    const names: Name[] = [];
    for (const id of new Set([...this.fromTop, ...homes.keys()])) {
      const home = homes.get(id);
      if (!home) continue;
      const trading = this.fromTop.includes(id) ? TRADING_PX : 0;
      const isLower = ({ box }: Name) => box.bottom > home.box.bottom + trading;
      const at = names.findIndex(isLower);
      names.splice(at < 0 ? names.length : at, 0, {
        id,
        ...home,
        shift: 0,
        pushFromEdge: 0,
      });
    }
    this.fromTop = names.map(({ id }) => id);
    return names;
  }
}

/** Undone once nothing pushes the name that way, so that it can go back. */
function pushFromEdges(name: Name): void {
  const { box, highest, lowest, shift, pushFromEdge } = name;
  const free = shift - pushFromEdge;
  name.shift = MathUtils.clamp(free, highest - box.top, lowest - box.bottom);
  name.pushFromEdge = name.shift - free;
}

/** How much two names are above each other, where 1 is as good as entirely. */
function shareAbove(upper: Box, lower: Box): number {
  const across =
    Math.min(upper.right, lower.right) - Math.max(upper.left, lower.left);
  return MathUtils.clamp((across + BETWEEN_PX) / PASSING_PX, 0, 1);
}
