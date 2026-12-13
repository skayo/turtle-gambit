import { Color } from "three";
import type { SeenWorld } from "../seen-world.ts";
import {
  boxFace,
  DIRECTIONS,
  type Direction,
  type Point,
  type Tile,
  WHITE,
  WHOLE_PICTURE,
} from "../shape.ts";
import type { Textures } from "../textures.ts";
import { type Position, plus, SIDES } from "../world.ts";

/** What a mesh of faces needs, with four entries in a row for each face. */
export type Faces = {
  position: number[];
  uv: number[];
  tile: number[];
  color: number[];
  /** The corners of every triangle, for the blocks and for the unseen walls. */
  blocks: number[];
  unseen: number[];
};

type Seen = Pick<SeenWorld, "blockAt">;
type Paint = { tile: Tile; color: readonly number[] };

/** How bright the game draws each side of a block. */
const SHADE: Record<Direction, number> = {
  up: 1,
  down: 0.5,
  north: 0.8,
  south: 0.8,
  east: 0.6,
  west: 0.6,
};
const LIGHT_PAST_A_BLOCK = 0.2;

const UNSEEN: Paint = { tile: WHITE, color: rgbOf("#08090b") };

const SIDES_OF_CUBE = DIRECTIONS.map((direction, i) => ({
  direction,
  toward: SIDES[i] as Position,
  corners: boxFace(direction, [0, 0, 0], [1, 1, 1]),
}));
type SideOfCube = (typeof SIDES_OF_CUBE)[number];

/** A block shows a face only toward open space. */
export function showsFace(
  block: string | null | undefined,
  beyond: string | null | undefined,
): block is string {
  return typeof block === "string" && beyond === null;
}

/**
 * The faces that spectator mode shows of some cells, measured from an origin.
 * From inside the rock the near walls of a tunnel are gone and the far ones
 * aren't. Where no turtle has looked beyond open space, there's a dark wall.
 */
export class FaceBuilder {
  private readonly seen: Seen;
  private readonly textures: Pick<Textures, "lookOf">;

  constructor(seen: Seen, textures: Pick<Textures, "lookOf">) {
    this.seen = seen;
    this.textures = textures;
  }

  facesOf(cells: Iterable<Position>, origin: Position): Faces {
    const faces: Faces = {
      position: [],
      uv: [],
      tile: [],
      color: [],
      blocks: [],
      unseen: [],
    };
    for (const cell of cells) {
      const block = this.seen.blockAt(cell);
      for (const side of SIDES_OF_CUBE) {
        const next = plus(cell, side.toward);
        const beyond = this.seen.blockAt(next);
        if (showsFace(block, beyond)) {
          const paint = this.paintOf(block, side.direction);
          faces.blocks.push(...this.add(faces, origin, cell, side, paint));
        } else if (block === null && beyond === undefined) {
          const back = opposite(side);
          faces.unseen.push(...this.add(faces, origin, next, back, UNSEEN));
        }
      }
    }
    return faces;
  }

  private paintOf(block: string, direction: Direction): Paint {
    const { tiles, color } = this.textures.lookOf(block);
    const [top, side, bottom] = tiles;
    const tile =
      direction === "up" ? top : direction === "down" ? bottom : side;
    return { tile, color: rgbOf(color) };
  }

  /** Adds one face and returns its two triangles. */
  private add(
    faces: Faces,
    origin: Position,
    cell: Position,
    side: SideOfCube,
    { tile, color }: Paint,
  ): number[] {
    const first = faces.position.length / 3;
    const light = this.lightAtCorners(cell, side);
    side.corners.forEach(([x, y, z], i) => {
      faces.position.push(
        cell.x - origin.x + x - 0.5,
        cell.y - origin.y + y - 0.5,
        cell.z - origin.z + z - 0.5,
      );
      faces.uv.push(...(WHOLE_PICTURE[i] ?? []));
      faces.tile.push(...tile);
      faces.color.push(...color.map((c) => c * (light[i] ?? 1)));
    });

    // Cut along the brighter diagonal, so a dark corner shades evenly.
    const [a = 0, b = 0, c = 0, d = 0] = light;
    const cut = a + c >= b + d ? [0, 1, 2, 0, 2, 3] : [1, 2, 3, 1, 3, 0];
    return cut.map((corner) => first + corner);
  }

  // The game's smooth lighting: a corner is as bright as the average of the four
  // cells that meet there in front of the face. One of them is open.
  private lightAtCorners(cell: Position, side: SideOfCube): number[] {
    const front = plus(cell, side.toward);
    return side.corners.map((corner) => {
      const [one, other] = stepsAlong(side, corner);
      const isOneSolid = this.isSolid(plus(front, one));
      const isOtherSolid = this.isSolid(plus(front, other));
      const isDiagonalSolid =
        (isOneSolid && isOtherSolid) ||
        this.isSolid(plus(plus(front, one), other));
      const solid = [isOneSolid, isOtherSolid, isDiagonalSolid].filter(Boolean);
      const dark = solid.length * (1 - LIGHT_PAST_A_BLOCK);
      return SHADE[side.direction] * (1 - dark / 4);
    });
  }

  private isSolid(cell: Position): boolean {
    return this.seen.blockAt(cell) !== null;
  }
}

/** The two steps across a face that lead from its middle toward a corner. */
function stepsAlong(
  { toward }: SideOfCube,
  [x, y, z]: Point,
): [Position, Position] {
  const across = [
    { x: x * 2 - 1, y: 0, z: 0 },
    { x: 0, y: y * 2 - 1, z: 0 },
    { x: 0, y: 0, z: z * 2 - 1 },
  ].filter(
    (step) => !(step.x * toward.x + step.y * toward.y + step.z * toward.z),
  );
  return across as [Position, Position];
}

function opposite({ toward }: SideOfCube): SideOfCube {
  const back = SIDES_OF_CUBE.find(
    (side) =>
      side.toward.x === -toward.x &&
      side.toward.y === -toward.y &&
      side.toward.z === -toward.z,
  );
  return back as SideOfCube;
}

function rgbOf(color: string): readonly number[] {
  return new Color(color).convertLinearToSRGB().toArray();
}
