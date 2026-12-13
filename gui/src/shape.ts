export type Point = readonly [x: number, y: number, z: number];

/** The names that block models use, in the order of SIDES. */
export const DIRECTIONS = [
  "up",
  "down",
  "north",
  "east",
  "south",
  "west",
] as const;
export type Direction = (typeof DIRECTIONS)[number];

/** A tile's column, row, and width in the block sheet, counted in 16 pixels. */
export type Tile = readonly [column: number, row: number, width: number];

/**
 * A flat piece of a block. Its corners start at the picture's top left and go
 * around counterclockwise, as seen from outside, and measure the block as 1.
 */
export type Quad = {
  direction: Direction;
  corners: readonly Point[];
  /** Where each corner lies on the picture, whose top left is 0, 0. */
  uv: readonly (readonly [number, number])[];
  tile: Tile;
  /** Red, green, and blue to color the picture in with, from 0 to 1. */
  color?: Point;
};

/** The first tile on every sheet. A block without a picture colors it in. */
export const WHITE: Tile = [0, 0, 1];

// 0 stands for the low end of a box along that axis, and 1 for the high end.
const BOX_CORNERS: Record<Direction, readonly Point[]> = {
  up: corners("010 011 111 110"),
  down: corners("001 000 100 101"),
  north: corners("110 100 000 010"),
  east: corners("111 101 100 110"),
  south: corners("011 001 101 111"),
  west: corners("010 000 001 011"),
};

export const WHOLE_PICTURE = [
  [0, 0],
  [0, 1],
  [1, 1],
  [1, 0],
] as const;

/** The corners of one face of a box, in the order a quad has them. */
export function boxFace(direction: Direction, low: Point, high: Point) {
  const ends = [low, high];
  return BOX_CORNERS[direction].map(
    (corner) =>
      corner.map((end, axis) => ends[end]?.[axis]) as unknown as Point,
  );
}

/** A box with the same picture over each whole side. */
export function boxQuads(low: Point, high: Point, tile = WHITE): Quad[] {
  return DIRECTIONS.map((direction) => ({
    direction,
    corners: boxFace(direction, low, high),
    uv: WHOLE_PICTURE,
    tile,
  }));
}

function corners(ends: string): readonly Point[] {
  return ends
    .split(" ")
    .map((corner) => [...corner].map(Number) as unknown as Point);
}
