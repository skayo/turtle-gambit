import type { Sight } from "../seen-world.ts";
import { DIRECTIONS } from "../shape.ts";
import { type Position, SEA_LEVEL, SIDES } from "../world.ts";
import { LightKinds, MOST_LIGHT } from "./light-kinds.ts";

const SIZE = 16;
const LAYER = SIZE * SIZE;
export const PLACES = SIZE * LAYER;
const LAST = SIZE - 1;
/** Where no solid block has been seen in open air. */
export const NOWHERE = -32768;
/** The section with sea level in it. */
const SEA_SECTION = Math.floor(SEA_LEVEL / SIZE);

export const MOST_WATER = 255;

/** What a section keeps for each place: two kinds of light, and the water over it. */
export const LAMPS = 0;
export const SKY = 1;
export const WATER = 2;
export type Channel = typeof LAMPS | typeof SKY;
export type Levels = readonly [
  lamps: Uint8Array,
  sky: Uint8Array,
  water: Uint8Array,
];

/** A cube of places. The one at x, y, z in it has the number x + 16z + 256y. */
export type LightSection = {
  /** Its lowest corner. */
  readonly origin: Position;
  readonly column: Column;
  /** What the turtles have seen in each place. */
  readonly sights: Sight[];
  readonly kinds: Uint16Array;
  readonly levels: Levels;
  /** What touches each of its sides, in the order of DIRECTIONS. */
  readonly beside: (LightSection | undefined)[];
  /** What the levels were before the changes under way. */
  before: Levels | undefined;
};

/** All the sections over each other, by their height in sections. */
type Column = {
  readonly sections: Map<number, LightSection>;
  /** The highest solid block seen at sea level or over it, for each x + 16z. */
  readonly highest: Int16Array;
};

export const [UP, DOWN] = [
  DIRECTIONS.indexOf("up"),
  DIRECTIONS.indexOf("down"),
];

// How a place's number changes with one step each way, in a section and over its
// edge, and which of its bits say where that edge is.
const STEP = [LAYER, -LAYER, -SIZE, 1, SIZE, -1];
const OVER = STEP.map((step) => -step * LAST);
const SHIFT = [8, 8, 4, 0, 4, 0];
const EDGE = [LAST, 0, 0, LAST, LAST, 0];

export function isAtEdge(place: number, direction: number): boolean {
  return ((place >> (SHIFT[direction] ?? 0)) & LAST) === EDGE[direction];
}

/** The number of the next place some way, also if that's in the next section. */
export function stepped(place: number, direction: number): number {
  const steps = isAtEdge(place, direction) ? OVER : STEP;
  return place + (steps[direction] ?? 0);
}

export function placeOf({ x, y, z }: Position): number {
  return (x & LAST) | ((z & LAST) << 4) | ((y & LAST) << 8);
}

/** How bright the sky is where no section is: all of that is rock or open air. */
export function skyBeyond(y: number): number {
  return y >= SEA_LEVEL ? MOST_LIGHT : 0;
}

/**
 * The light of every place in the sections that something was seen in, or that a
 * lamp shines into. From sea level up, a column has all its sections up to the
 * highest one, so there's nothing but open air where one is missing.
 */
export class LightSections {
  readonly columns = new Map<number, Column>();
  private readonly kinds: LightKinds;

  constructor(kinds: LightKinds) {
    this.kinds = kinds;
  }

  at(x: number, y: number, z: number): LightSection | undefined {
    return this.columns.get(columnKey(x, z))?.sections.get(y >> 4);
  }

  /** The section that a place is in, made if there's none. */
  around({ x, y, z }: Position): LightSection {
    const column = this.columnAt(x, z);
    const known = column.sections.get(y >> 4);
    if (known) return known;
    const high = y >> 4;
    for (let at = Math.min(SEA_SECTION, high); at < high; at++) {
      if (at >= SEA_SECTION && !column.sections.has(at)) {
        this.add(column, x, at, z);
      }
    }
    return this.add(column, x, high, z);
  }

  private columnAt(x: number, z: number): Column {
    const key = columnKey(x, z);
    const known = this.columns.get(key);
    if (known) return known;
    const column = {
      sections: new Map(),
      highest: new Int16Array(LAYER).fill(NOWHERE),
    };
    this.columns.set(key, column);
    return column;
  }

  private add(column: Column, x: number, high: number, z: number) {
    const origin = { x: x & ~LAST, y: high * SIZE, z: z & ~LAST };
    const section: LightSection = {
      origin,
      column,
      sights: new Array<Sight>(PLACES).fill(undefined),
      kinds: new Uint16Array(PLACES),
      levels: [
        new Uint8Array(PLACES),
        new Uint8Array(PLACES),
        new Uint8Array(PLACES),
      ],
      beside: SIDES.map((side) =>
        this.at(
          origin.x + side.x * SIZE,
          origin.y + side.y * SIZE,
          origin.z + side.z * SIZE,
        ),
      ),
      before: undefined,
    };
    const firstOpen = Math.max(SEA_LEVEL - origin.y, 0) * LAYER;
    if (firstOpen < PLACES) {
      section.kinds.fill(LightKinds.UNSEEN_AIR, firstOpen);
      section.levels[SKY].fill(MOST_LIGHT, firstOpen);
    }
    section.beside.forEach((other, direction) => {
      if (other) other.beside[BACK[direction] ?? 0] = section;
    });
    column.sections.set(high, section);
    this.coverWithWater(section);
    return section;
  }

  /** Has its highest places know the water over them, if that was seen earlier. */
  private coverWithWater(section: LightSection): void {
    const above = section.beside[UP];
    if (!above) return;
    for (let at = 0; at < LAYER; at++) {
      section.levels[WATER][PLACES - LAYER + at] = this.waterUnder(above, at);
    }
  }

  /** How much water stands over the place right under this one. */
  waterUnder({ kinds, levels }: LightSection, place: number): number {
    if (!this.kinds.isWater[kinds[place] ?? 0]) return 0;
    return Math.min((levels[WATER][place] ?? 0) + 1, MOST_WATER);
  }
}

/** The number of the direction opposite to each. */
export const BACK = SIDES.map(({ x, y, z }) =>
  SIDES.findIndex((s) => s.x === -x && s.y === -y && s.z === -z),
);

// No world is wider than 2^22 sections, so this fits into a number exactly.
function columnKey(x: number, z: number): number {
  return ((x >> 4) + 2 ** 21) * 2 ** 22 + (z >> 4) + 2 ** 21;
}
