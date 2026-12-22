import type { BlockShapes, Shape } from "../block-shapes.ts";
import { glowOf } from "../glow.ts";
import type { Sight } from "../seen-world.ts";
import { DIRECTIONS, opposite, type Quad, WHITE } from "../shape.ts";
import type { Block } from "../world.ts";

export const MOST_LIGHT = 15;
const ALL_QUARTERS = 0b1111;

// These fill their whole space, but some light gets through.
const DIMS_A_LITTLE =
  /leaves$|shulker_box$|:(cobweb|(frosted_)?ice|slime_block|honey_block|mangrove_roots|powder_snow|spawner|trial_spawner|vault|beacon|chorus_plant|chorus_flower|fluid_tank|urn)$/;
// The game asks only these whether their shape stops light at a side. A closed
// trapdoor or a chest lets it all through.
const STOPS_AT_SIDES =
  /_(slab|stairs)$|:((sticky_)?piston|piston_head|farmland|dirt_path|enchanting_table|end_portal_frame|daylight_detector|lectern|stonecutter|snow|(calibrated_)?sculk_sensor|sculk_shrieker)$/;

/** Two numbers between which a side of a block is cut in half. */
const HALVES = [
  [0, 0.5],
  [0.5, 1],
] as const;

/** What a place does to the light around it. */
type Kind = {
  /** How much light it takes away. 0 still costs a level, except straight down. */
  dims: number;
  /** How much light it gives. */
  gives: number;
  /** Which quarters of each side stop light, as four bits for each direction. */
  closed: number;
  isWater: boolean;
  isSolid: boolean;
};

const OPEN: Kind = {
  dims: 0,
  gives: 0,
  closed: 0,
  isWater: false,
  isSolid: false,
};

/**
 * Numbers for all the ways in which places on the map take part in the light, so
 * that one number for each place is enough.
 */
export class LightKinds {
  /** Rock that no turtle has seen. */
  static readonly UNSEEN = 0;
  /** Open air that no turtle has seen. */
  static readonly UNSEEN_AIR = 1;
  static readonly AIR = 2;

  // Lists of numbers, since they're read millions of times.
  readonly dims: number[] = [];
  readonly gives: number[] = [];
  readonly closed: number[] = [];
  readonly isWater: boolean[] = [];
  readonly isSolid: boolean[] = [];

  private readonly shapes: BlockShapes;
  private readonly known = new Map<string, number>();
  private readonly ofBlock = new WeakMap<Block, number>();

  constructor(shapes: BlockShapes) {
    this.shapes = shapes;
    this.add({ ...OPEN, dims: MOST_LIGHT });
    this.add(OPEN);
    this.add(OPEN);
  }

  /** The kind of a block that a turtle has seen, or of open space. */
  of(sight: NonNullable<Sight> | null): number {
    if (!sight) return LightKinds.AIR;
    const known = this.ofBlock.get(sight);
    if (known !== undefined) return known;
    const kind = this.kindOf(sight);
    const key = JSON.stringify(kind);
    const number = this.known.get(key) ?? this.add(kind);
    this.known.set(key, number);
    this.ofBlock.set(sight, number);
    return number;
  }

  /** Whether two kinds do the same to the light. */
  areAlike(a: number, b: number): boolean {
    return (
      this.dims[a] === this.dims[b] &&
      this.gives[a] === this.gives[b] &&
      this.closed[a] === this.closed[b]
    );
  }

  /** Whether the sides where two places touch let light through together. */
  isOpenBetween(from: number, to: number, direction: number): boolean {
    const [a = 0, b = 0] = [this.closed[from], this.closed[to]];
    if (a === 0 && b === 0) return true;
    const quarters =
      (a >> (direction * 4)) | (b >> ((OPPOSITE[direction] ?? 0) * 4));
    return (quarters & ALL_QUARTERS) !== ALL_QUARTERS;
  }

  private add({ dims, gives, closed, isWater, isSolid }: Kind): number {
    this.dims.push(dims);
    this.gives.push(gives);
    this.closed.push(closed);
    this.isWater.push(isWater);
    return this.isSolid.push(isSolid) - 1;
  }

  private kindOf(block: Block): Kind {
    const { name } = block;
    const isSolid = this.shapes.isSolid(block);
    const liquid = this.shapes.liquidIn(block);
    const isDark = isSolid || name === "minecraft:tinted_glass";
    const isDim = liquid !== undefined || DIMS_A_LITTLE.test(name);
    const shape = this.shapes.at(block, { x: 0, y: 0, z: 0 });
    return {
      dims: isDark ? MOST_LIGHT : Number(isDim),
      gives: glowOf(block),
      closed: !isDark && STOPS_AT_SIDES.test(name) ? closedIn(shape) : 0,
      isWater: liquid?.name === "minecraft:water",
      isSolid,
    };
  }
}

const OPPOSITE = DIRECTIONS.map((side) => DIRECTIONS.indexOf(opposite(side)));

/** A quarter of each side of a block, in turn, as a face that touches the side. */
const QUARTERS: readonly Quad[] = DIRECTIONS.flatMap((side) =>
  HALVES.flatMap((down) =>
    HALVES.map((across): Quad => {
      const isLow = side === "down" || side === "north" || side === "west";
      // The other block's face, which lies in the same plane from its own side.
      const plane = isLow ? 1 : 0;
      const points = across.flatMap((a) => down.map((b) => [a, b] as const));
      return {
        direction: opposite(side),
        corners: points.map(([a, b]) => {
          if (side === "up" || side === "down") return [a, plane, b];
          return side === "north" || side === "south"
            ? [a, b, plane]
            : [plane, b, a];
        }),
        uv: [],
        tile: WHITE,
        hiddenFrom: opposite(side),
        isEvenlyLit: false,
        staysBright: false,
        color: [1, 1, 1],
      };
    }),
  ),
);

function closedIn(shape: Shape): number {
  return QUARTERS.reduce(
    (bits, quarter, i) => bits | (Number(shape.hides(quarter, false)) << i),
    0,
  );
}
