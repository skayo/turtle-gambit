import { Vector3 } from "three";
import { type BlockShapes, isFlush, type Shape } from "../block-shapes.ts";
import { liquidFaces } from "../liquids.ts";
import { joinedUp } from "../seamless.ts";
import type { SeenWorld } from "../seen-world.ts";
import {
  CLEAR,
  DIRECTIONS,
  type Direction,
  opposite,
  type Point,
  plainBox,
  type Quad,
  quadsOf,
  sideOf,
  WHITE,
  WHOLE_BLOCK,
} from "../shape.ts";
import { type Block, type Position, plus, SEA_LEVEL, UP } from "../world.ts";
import { MOST_LIGHT } from "./light-kinds.ts";
import { type LightAround, waterIn } from "./seen-light.ts";
import { tileAsVec4 } from "./sheet-picture.ts";
import {
  atCorners,
  axesOf,
  beside,
  type CornerLight,
  evenLight,
  IN_DAYLIGHT,
  overSide,
  smoothLight,
} from "./smooth-light.ts";
import { isWater, SURFACE, UNSEEN_WATER } from "./water.ts";

/**
 * The kinds of face, in the order of a pass's materials. A `seaEnd` faces out of
 * the sea where nobody has seen it go on.
 */
export const KINDS = ["solid", "clear", "seaEnd"] as const;
type Kind = (typeof KINDS)[number];

/** What a mesh of faces needs, with four entries in a row for each face. */
export type Faces = {
  position: number[];
  uv: number[];
  tile: number[];
  /** The tint, darker on some sides and in corners. */
  color: number[];
  /**
   * How bright it is by the light of blocks and by daylight, each from 0 to 1, and
   * how many blocks of water stand over the place in front.
   */
  light: number[];
  /** Which way it faces, or 0, 0, 0 if it's as bright from any side. */
  facing: number[];
  /** How much light its block gives, from 0 to 1. */
  glow: number[];
  /** The corners of every triangle. */
  triangles: Record<Kind, number[]>;
  /** The animations among the pictures. */
  moving: Set<number>;
};

/** How bright the game draws each side of a block. */
export const SHADE: Record<Direction, number> = {
  up: 1,
  down: 0.5,
  north: 0.8,
  south: 0.8,
  east: 0.6,
  west: 0.6,
};
const LIGHT_PAST_A_BLOCK = 0.2;
const NO_WAY: Point = [0, 0, 0];

const UNSEEN = quadsOf([plainBox(...WHOLE_BLOCK)], [WHITE]).map((quad) => ({
  ...quad,
  color: [0.19, 0.21, 0.25] as const,
}));
const UNSEEN_IN_WATER = UNSEEN.map((quad) => ({
  ...quad,
  color: UNSEEN_WATER,
}));
const UNSEEN_TO_SURFACE = UNSEEN_IN_WATER.map((quad) => {
  if (quad.direction === "up") return quad; // the floor under it
  const upTo = ([x, y, z]: Point): Point => [x, Math.min(y, SURFACE), z];
  return { ...quad, corners: quad.corners.map(upTo) };
});

const WALLS_IN_WATER = new Set<Quad>([
  ...UNSEEN_IN_WATER,
  ...UNSEEN_TO_SURFACE,
]);

/** A face that shows, and the cell that it's a face of. */
export type Shown = readonly [Quad, Position];

/**
 * The faces that spectator mode shows. A block shows a face unless the block
 * beside it hides it, and rock that no turtle has looked at counts as hiding
 * it. So from inside the rock the near walls of a tunnel are gone and the far
 * ones aren't.
 */
export class FaceBuilder {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly shapes: BlockShapes;
  private readonly light: LightAround | undefined;

  /** Without any light to go by, every face is in full daylight. */
  constructor(
    seen: Pick<SeenWorld, "blockAt">,
    shapes: BlockShapes,
    light?: LightAround,
  ) {
    this.seen = seen;
    this.shapes = shapes;
    this.light = light;
  }

  /** The faces that show of the block in a cell. */
  facesAt(cell: Position): readonly Quad[] {
    const block = this.seen.blockAt(cell);
    if (!block) return [];
    const around = DIRECTIONS.map((side) => plus(cell, sideOf(side)));
    const isOutdoors = around.some((next) => this.isOutdoors(next));
    const beside = around.map((next) => ({
      next,
      sight: this.seen.blockAt(next),
      isWall: this.isSolid(next, isOutdoors),
    }));
    const isBuried = beside.every(({ isWall }) => isWall);
    if (isBuried && this.shapes.isSolid(block)) return [];

    const shape = this.shapeOf(block, cell);
    const liquid = this.liquidFacesOf(block, cell).filter(
      (quad) => !shape.hidesLiquid(quad),
    );
    const shown = [...shape.quads, ...liquid].filter((quad) => {
      const past =
        quad.hiddenFrom && beside[DIRECTIONS.indexOf(quad.hiddenFrom)];
      if (!past) return true;
      const { next, sight, isWall } = past;
      if (isWall) return false;
      if (!sight) return true;
      // Leaves show through each other, unlike glass.
      const isOneBody = sight.name === block.name && !/leaves/.test(block.name);
      return !this.shapes.at(sight, next).hides(quad, isOneBody);
    });
    return shown.flatMap((quad) =>
      joinedUp(quad, (from) => this.seen.blockAt(plus(cell, from))),
    );
  }

  /**
   * All the faces of the block in a cell, hidden ones too. A liquid's go from its
   * floor to as high as it stands there. Where no turtle has looked, they're a
   * dark wall on every side.
   */
  wholeAt(cell: Position): readonly Quad[] {
    const block = this.seen.blockAt(cell);
    if (block === undefined) return UNSEEN;
    if (!block) return [];
    const { quads } = this.shapeOf(block, cell);
    if (quads.length > 0) return quads;
    return [...this.shapes.alone(block), ...this.liquidFacesOf(block, cell)];
  }

  /** A mesh of some cells, measured from an origin. */
  facesOf(cells: Iterable<Position>, origin: Position): Faces {
    return this.meshOf(this.shownOf(cells), origin);
  }

  /** The faces that show in some cells, and the dark walls around those. */
  shownOf(cells: Iterable<Position>): Shown[] {
    const shown: Shown[] = [];
    for (const cell of cells) {
      for (const quad of this.facesAt(cell)) shown.push([quad, cell]);
      shown.push(...this.unseenWallsOf(cell));
    }
    return shown;
  }

  meshOf(shown: readonly Shown[], origin: Position): Faces {
    const faces: Faces = {
      position: [],
      uv: [],
      tile: [],
      color: [],
      light: this.lightOf(shown),
      facing: [],
      glow: [],
      triangles: { solid: [], clear: [], seaEnd: [] },
      moving: new Set(),
    };
    for (const [quad, cell] of shown) {
      const kind = quad.tile[3] === CLEAR ? "clear" : "solid";
      const triangles = this.add(faces, quad, cell, origin);
      faces.triangles[kind].push(...triangles);
      const isInSea = WALLS_IN_WATER.has(quad) && this.isInSea(cell, quad);
      if (isInSea) faces.triangles.seaEnd.push(...triangles.toReversed());
    }
    return faces;
  }

  /** The `light` of a mesh, which can change without any of its faces. */
  lightOf(shown: readonly Shown[]): number[] {
    const list: number[] = [];
    for (const [quad, cell] of shown) {
      const glows = this.glowAt(cell) > 0;
      for (const [lamps, sky, water] of this.lightOn(quad, cell)) {
        list.push(glows ? 1 : lamps, sky, water);
      }
    }
    return list;
  }

  private shapeOf(block: Block, cell: Position): Shape {
    return this.shapes.at(block, cell, (side) =>
      this.seen.blockAt(plus(cell, sideOf(side))),
    );
  }

  private liquidFacesOf(block: Block, cell: Position): readonly Quad[] {
    const liquid = this.shapes.liquidIn(block);
    if (!liquid) return [];
    return liquidFaces(liquid, (x, y, z) => {
      const sight = this.seen.blockAt(plus(cell, { x, y, z }));
      if (sight === null) return 0;
      const other = sight && this.shapes.liquidIn(sight);
      if (!other) return undefined;
      return other.name === liquid.name ? other.amount : 0;
    });
  }

  /** A dark wall wherever you could look past a cell into rock nobody has seen. */
  unseenWallsOf(cell: Position): Shown[] {
    const block = this.seen.blockAt(cell);
    if (block === undefined || this.isOutdoors(cell)) return [];
    const walls = this.wallsIn(cell);
    return DIRECTIONS.flatMap((side): Shown[] => {
      const next = plus(cell, sideOf(side));
      if (this.seen.blockAt(next) !== undefined) return [];
      if (block && this.shapes.at(block, cell).closes(side)) return [];
      const wall = walls[DIRECTIONS.indexOf(opposite(side))];
      return wall ? [[wall, next]] : [];
    });
  }

  /** The walls around a cell, which are blue in water and end at its surface. */
  private wallsIn(cell: Position): readonly Quad[] {
    if (!isWater(this.seen.blockAt(cell), this.shapes)) return UNSEEN;
    const above = this.seen.blockAt(plus(cell, UP));
    const isAtSurface = above !== undefined && !isWater(above, this.shapes);
    return isAtSurface ? UNSEEN_TO_SURFACE : UNSEEN_IN_WATER;
  }

  /** Whether a wall in water stands in the sea, and not in a cave's. */
  private isInSea(cell: Position, { direction }: Quad): boolean {
    if (!this.light) return false;
    const water = plus(cell, sideOf(direction));
    return water.y + waterIn(this.light.packedIn(water)) === SEA_LEVEL - 1;
  }

  /** Adds one face and returns its two triangles. */
  private add(
    faces: Faces,
    quad: Quad,
    cell: Position,
    origin: Position,
  ): number[] {
    const first = faces.position.length / 3;
    const [, , , , moving] = quad.tile;
    if (moving !== undefined) faces.moving.add(moving);
    const shades = this.shadesOn(quad, cell);
    const facing = quad.isEvenlyLit ? NO_WAY : wayOf(quad);
    const glow = this.glowAt(cell) / MOST_LIGHT;
    quad.corners.forEach(([x, y, z], i) => {
      const shade = shades[i] ?? 1;
      faces.position.push(
        cell.x - origin.x + x - 0.5,
        cell.y - origin.y + y - 0.5,
        cell.z - origin.z + z - 0.5,
      );
      faces.uv.push(...(quad.uv[i] ?? []));
      faces.tile.push(...tileAsVec4(quad.tile));
      faces.color.push(...quad.color.map((channel) => channel * shade));
      faces.facing.push(...facing);
      faces.glow.push(glow);
    });

    // Cut along the brighter diagonal, so a dark corner shades evenly.
    const [a = 0, b = 0, c = 0, d = 0] = shades;
    const cut = a + c >= b + d ? [0, 1, 2, 0, 2, 3] : [1, 2, 3, 1, 3, 0];
    return cut.map((corner) => first + corner);
  }

  private lightOn(quad: Quad, cell: Position): readonly CornerLight[] {
    if (!this.light) return quad.corners.map(() => IN_DAYLIGHT);
    if (!this.isEven(quad, cell)) return smoothLight(quad, cell, this.light);
    const light = evenLight(quad, cell, this.light);
    return quad.corners.map(() => light);
  }

  /** Whether no corner of a face is darker, as on what gives light itself. */
  private isEven(quad: Quad, cell: Position): boolean {
    return Boolean(quad.staysBright) || this.glowAt(cell) > 0;
  }

  private glowAt(cell: Position): number {
    return this.light?.glowAt(cell) ?? 0;
  }

  // The game's soft corners: that of a cell is as bright as the average of the
  // four cells that meet there in front of the face. One of them is open.
  // A face smaller than a whole side takes its shade from between the corners.
  private shadesOn(quad: Quad, cell: Position): number[] {
    const { direction, corners } = quad;
    const shade = quad.isEvenlyLit ? 1 : SHADE[direction];
    if (this.isEven(quad, cell)) return corners.map(() => shade);

    const front = isFlush(quad) ? plus(cell, sideOf(direction)) : cell;
    const inFront = this.seen.blockAt(front);
    // Past water that a turtle has seen there's more of it, and no rock.
    const isInOpen = inFront === undefined || isWater(inFront, this.shapes);
    const isOutdoors = isInOpen || this.isOutdoors(front);
    const axes = axesOf(direction);
    const isSolid = (a: number, b: number) =>
      this.isSolid(beside(front, axes, a, b), isOutdoors);
    const [left, right] = [isSolid(-1, 0), isSolid(1, 0)];
    const [low, high] = [isSolid(0, -1), isSolid(0, 1)];
    const shades = atCorners((a, b) => {
      const one = a < 0 ? left : right;
      const other = b < 0 ? low : high;
      const isCornerSolid = (one && other) || isSolid(a, b);
      const solid = Number(one) + Number(other) + Number(isCornerSolid);
      return shade * (1 - (solid * (1 - LIGHT_PAST_A_BLOCK)) / 4);
    });
    return overSide(quad, shades);
  }

  /** Where no turtle has looked is rock, unless it's beside a place outdoors. */
  private isSolid(cell: Position, isBesideOutdoors: boolean): boolean {
    const block = this.seen.blockAt(cell);
    if (block === undefined) return !isBesideOutdoors;
    return block !== null && this.shapes.isSolid(block);
  }

  /**
   * Whether a place that a turtle has seen is in the open air. No turtle sees the
   * sky, so this goes by its height and by what's right above it.
   */
  private isOutdoors(cell: Position): boolean {
    const isOpen = !this.isSolid(cell, false);
    return cell.y >= SEA_LEVEL && isOpen && !this.isSolid(plus(cell, UP), true);
  }
}

/** Which way a face faces, straight out of it. */
function wayOf({ corners }: Quad): Point {
  const [a, b, c, d] = corners.map((corner) => new Vector3(...corner));
  if (!a || !b || !c || !d) return NO_WAY;
  const { x, y, z } = c.sub(a).cross(d.sub(b)).normalize();
  return [x, y, z];
}
