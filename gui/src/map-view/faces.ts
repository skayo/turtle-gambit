import { across, type BlockShapes, isFlush } from "../block-shapes.ts";
import { liquidFaces } from "../liquids.ts";
import type { SeenWorld } from "../seen-world.ts";
import {
  CLEAR,
  DIRECTIONS,
  type Direction,
  opposite,
  plainBox,
  type Quad,
  quadsOf,
  sideOf,
  WHITE,
  WHOLE_BLOCK,
} from "../shape.ts";
import { type Block, type Position, plus, SEA_LEVEL, UP } from "../world.ts";
import { tileAsVec4 } from "./sheet-picture.ts";

/** The kinds of face, in the order they're drawn. */
export const KINDS = ["solid", "clear"] as const;
type Kind = (typeof KINDS)[number];

/** What a mesh of faces needs, with four entries in a row for each face. */
export type Faces = {
  position: number[];
  uv: number[];
  tile: number[];
  color: number[];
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

const [X, Y, Z] = [
  { x: 1, y: 0, z: 0 },
  { x: 0, y: 1, z: 0 },
  { x: 0, y: 0, z: 1 },
];

const UNSEEN = quadsOf([plainBox(...WHOLE_BLOCK)], [WHITE]).map((quad) => ({
  ...quad,
  color: [0.19, 0.21, 0.25] as const,
}));

/**
 * The faces that spectator mode shows. A block shows a face unless the block
 * beside it hides it, and rock that no turtle has looked at counts as hiding
 * it. So from inside the rock the near walls of a tunnel are gone and the far
 * ones aren't.
 */
export class FaceBuilder {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly shapes: BlockShapes;

  constructor(seen: Pick<SeenWorld, "blockAt">, shapes: BlockShapes) {
    this.seen = seen;
    this.shapes = shapes;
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

    const shape = this.shapes.at(block, cell);
    const arms = this.armsOf(block, cell);
    const liquid = this.liquidFacesOf(block, cell).filter(
      (quad) => !shape.hidesLiquid(quad),
    );
    return [...shape.quads, ...arms, ...liquid].filter((quad) => {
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
    const { quads } = this.shapes.at(block, cell);
    if (quads.length > 0) return [...quads, ...this.armsOf(block, cell)];
    return [...this.shapes.alone(block), ...this.liquidFacesOf(block, cell)];
  }

  /** A mesh of some cells, measured from an origin. */
  facesOf(cells: Iterable<Position>, origin: Position): Faces {
    const faces: Faces = {
      position: [],
      uv: [],
      tile: [],
      color: [],
      triangles: { solid: [], clear: [] },
      moving: new Set(),
    };
    for (const cell of cells) {
      for (const quad of this.facesAt(cell)) {
        const kind = quad.tile[3] === CLEAR ? "clear" : "solid";
        faces.triangles[kind].push(...this.add(faces, quad, cell, origin));
      }
      for (const [quad, next] of this.unseenWallsOf(cell)) {
        faces.triangles.solid.push(...this.add(faces, quad, next, origin));
      }
    }
    return faces;
  }

  private armsOf(block: Block, cell: Position): readonly Quad[] {
    return this.shapes.armsOf(block, (side) =>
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
  unseenWallsOf(cell: Position): [Quad, Position][] {
    const block = this.seen.blockAt(cell);
    if (block === undefined || this.isOutdoors(cell)) return [];
    return DIRECTIONS.flatMap((side): [Quad, Position][] => {
      const next = plus(cell, sideOf(side));
      if (this.seen.blockAt(next) !== undefined) return [];
      if (block && this.shapes.at(block, cell).closes(side)) return [];
      const wall = UNSEEN[DIRECTIONS.indexOf(opposite(side))];
      return wall ? [[wall, next]] : [];
    });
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
    const light = this.lightOn(quad, cell);
    quad.corners.forEach(([x, y, z], i) => {
      const bright = light[i] ?? 1;
      faces.position.push(
        cell.x - origin.x + x - 0.5,
        cell.y - origin.y + y - 0.5,
        cell.z - origin.z + z - 0.5,
      );
      faces.uv.push(...(quad.uv[i] ?? []));
      faces.tile.push(...tileAsVec4(quad.tile));
      faces.color.push(...quad.color.map((channel) => channel * bright));
    });

    // Cut along the brighter diagonal, so a dark corner shades evenly.
    const [a = 0, b = 0, c = 0, d = 0] = light;
    const cut = a + c >= b + d ? [0, 1, 2, 0, 2, 3] : [1, 2, 3, 1, 3, 0];
    return cut.map((corner) => first + corner);
  }

  // The game's smooth lighting: the corner of a cell is as bright as the average
  // of the four cells that meet there in front of the face. One of them is open.
  // A face smaller than a whole side takes its light from between the corners.
  private lightOn(quad: Quad, cell: Position): number[] {
    const { direction, corners } = quad;
    const shade = quad.isEvenlyLit ? 1 : SHADE[direction];
    if (quad.staysBright) return corners.map(() => shade);

    const toward = sideOf(direction);
    const front = isFlush(quad) ? plus(cell, toward) : cell;
    const isShownUnseen = this.seen.blockAt(front) === undefined;
    const isOutdoors = isShownUnseen || this.isOutdoors(front);
    const [one, other] = toward.x ? [Z, Y] : toward.y ? [X, Z] : [X, Y];
    const lightAt = (a: number, b: number) => {
      const isSolid = (p: number, q: number) => {
        const next = {
          x: front.x + one.x * p + other.x * q,
          y: front.y + one.y * p + other.y * q,
          z: front.z + one.z * p + other.z * q,
        };
        return this.isSolid(next, isOutdoors);
      };
      const [beside, above] = [isSolid(a, 0), isSolid(0, b)];
      const isCornerSolid = (beside && above) || isSolid(a, b);
      const solid = Number(beside) + Number(above) + Number(isCornerSolid);
      return shade * (1 - (solid * (1 - LIGHT_PAST_A_BLOCK)) / 4);
    };
    const [low, high] = [
      [lightAt(-1, -1), lightAt(1, -1)],
      [lightAt(-1, 1), lightAt(1, 1)],
    ] as const;
    return corners.map((corner) => {
      const [u, v] = across(direction, corner);
      return mix(mix(...low, u), mix(...high, u), v);
    });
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

function mix(from: number, to: number, share: number): number {
  return from + (to - from) * Math.min(Math.max(share, 0), 1);
}
