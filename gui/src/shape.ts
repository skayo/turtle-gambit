import type { Seamless } from "./seamless.ts";
import { type Position, SIDES } from "./world.ts";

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

/** How much shows through a tile: nothing, its holes, or all of it. */
export const OPAQUE = 0;
export const HOLES = 1;
export const CLEAR = 2;

/** Where a picture is on its sheet, counted in 16 pixels. */
export type Tile = readonly [
  column: number,
  row: number,
  width: number,
  seeThrough: number,
  /** Which of the pack's animations it's the first frame of, if it moves. */
  animation?: number,
];

/** The first tile on every sheet. A block without a picture colors it in. */
export const WHITE: Tile = [0, 0, 1, OPAQUE];

/**
 * One face of a box. The numbers at the end cut a piece out of its picture, as
 * left, top, right, and bottom, in sixteenths. Without them it shows the piece
 * it would cover if the picture lay over that whole side of the block.
 */
export type BoxFace = readonly [
  direction: Direction,
  /** Which of the model's tiles is its picture. */
  tile: number,
  /** A block that touches this side of the block hides the face. */
  hiddenFrom: Direction | null,
  /** Whether the block colors it in, or the color that it always has. */
  tint: boolean | number,
  /** How far the picture is turned clockwise. */
  quarters: number,
  ...piece: number[],
];

/** A box in a block model, measured in sixteenths of a block. */
export type Box = {
  from: Point;
  to: Point;
  faces: readonly BoxFace[];
  tilt?: {
    origin: Point;
    axis: "x" | "y" | "z";
    angle: number;
    /** Stretches the box so that its tilted ends still reach the block's sides. */
    stretch?: true;
  };
  /** Every side is as bright as the top. */
  isEvenlyLit?: true;
  /** Blocks beside it never darken its corners. */
  staysBright?: true;
};

/**
 * A flat piece of a block that no box has as a side, measured in blocks. Such
 * pieces come from 3D model files.
 */
export type Patch = {
  /** Three or four, counterclockwise as seen from outside. */
  corners: readonly Point[];
  /** Where each corner lies on the picture, whose top left is 0, 0. */
  uv: readonly (readonly [number, number])[];
  tile: number;
  tint: boolean | number;
  isEvenlyLit?: true;
  staysBright?: true;
};

/** How a block's state turns its model, in quarters. */
export type Turn = { x?: number; y?: number; keepsPictureUpright?: boolean };

/** A flat piece of a block, which measures 1. */
export type Quad = {
  /** The side it faces, or the nearest one. */
  direction: Direction;
  /** Counterclockwise as seen from outside, from the picture's top left. */
  corners: readonly Point[];
  /** Where each corner lies on the picture, whose top left is 0, 0. */
  uv: readonly (readonly [number, number])[];
  tile: Tile;
  hiddenFrom: Direction | null;
  isEvenlyLit: boolean;
  staysBright: boolean;
  /** Red, green, and blue to color the picture in with, from 0 to 1. */
  color: Point;
  /** How it changes where the block joins up with those beside it. */
  seamless?: Seamless;
};

export const WHOLE_BLOCK = [
  [0, 0, 0],
  [16, 16, 16],
] as const;

const PLAIN: Point = [1, 1, 1];

// 0 stands for the low end of a box along that axis, and 1 for the high end.
const CORNERS: Record<Direction, readonly Point[]> = {
  up: corners("010 011 111 110"),
  down: corners("001 000 100 101"),
  north: corners("110 100 000 010"),
  east: corners("111 101 100 110"),
  south: corners("011 001 101 111"),
  west: corners("010 000 001 011"),
};

/** A color such as 0xff0000, which is red. */
export function rgb(hex: number): Point {
  return [(hex >> 16) / 255, ((hex >> 8) & 255) / 255, (hex & 255) / 255];
}

/** A picture that a model shows, and how it joins up, if it does. */
type Picture = Pick<Quad, "tile" | "seamless">;

/** A model's faces, turned as the block's state says and colored in. */
export function quadsOf(
  parts: readonly (Box | Patch)[],
  pictures: readonly (Tile | Picture)[],
  turn: Turn = {},
  tint = PLAIN,
): Quad[] {
  const pictureOf = (number: number): Picture => {
    const picture = pictures[number] ?? WHITE;
    return "tile" in picture ? picture : { tile: picture };
  };
  const colorOf = (own: boolean | number) =>
    typeof own === "number" ? rgb(own) : own ? tint : PLAIN;
  return parts.flatMap((part) => {
    const light = {
      isEvenlyLit: part.isEvenlyLit ?? false,
      staysBright: part.staysBright ?? false,
    };
    if ("corners" in part) {
      const corners = part.corners.map((point) => turnedPoint(point, turn));
      // Everything that draws a face goes by its four corners.
      const four = <T>(list: readonly T[]) =>
        [...list, ...list.slice(-1)].slice(0, 4);
      return [
        {
          ...light,
          direction: facingOf(corners),
          corners: four(corners),
          uv: four(part.uv),
          ...pictureOf(part.tile),
          hiddenFrom: sideTouchedBy(corners),
          color: colorOf(part.tint),
        },
      ];
    }
    return part.faces.map(
      ([direction, tile, hiddenFrom, own, quarters, ...piece]) => {
        const uv = turnedPicture(
          piece.length > 0 ? piece : pieceOver(direction, part),
          quarters,
        );
        return {
          ...light,
          direction: turned(direction, turn),
          corners: cornersOf(direction, part).map((p) => turnedPoint(p, turn)),
          uv: turn.keepsPictureUpright ? upright(uv, direction, turn) : uv,
          ...pictureOf(tile),
          hiddenFrom: hiddenFrom && turned(hiddenFrom, turn),
          color: colorOf(own),
        };
      },
    );
  });
}

/** The side of a block that a flat piece faces the most. */
function facingOf([
  a = PLAIN,
  b = PLAIN,
  c = PLAIN,
]: readonly Point[]): Direction {
  const [u, v] = [
    mapPoint(b, (end, i) => end - a[i]),
    mapPoint(c, (end, i) => end - a[i]),
  ];
  const out: Point = [
    u[1] * v[2] - u[2] * v[1],
    u[2] * v[0] - u[0] * v[2],
    u[0] * v[1] - u[1] * v[0],
  ];
  return sideNearest(out);
}

/** The side that something points to the most. */
export function sideNearest(vector: Point): Direction {
  const along = (side: Direction) => dot(vector, directionVector(side));
  return DIRECTIONS.reduce((best, side) =>
    along(side) > along(best) + 1e-6 ? side : best,
  );
}

/** The side of a block that a flat piece lies in and faces, if there is one. */
function sideTouchedBy(corners: readonly Point[]): Direction | null {
  const side = facingOf(corners);
  const [x, y, z] = directionVector(side);
  const axis = x ? 0 : y ? 1 : 2;
  const end = x + y + z > 0 ? 1 : 0;
  const isFlush = corners.every(
    (corner) => Math.abs(corner[axis] - end) < 1e-3,
  );
  return isFlush ? side : null;
}

export function turnedQuad(quad: Quad, turn: Turn): Quad {
  return {
    ...quad,
    direction: turned(quad.direction, turn),
    corners: quad.corners.map((corner) => turnedPoint(corner, turn)),
    hiddenFrom: quad.hiddenFrom && turned(quad.hiddenFrom, turn),
  };
}

/** A box with one picture over each of its sides. */
export function plainBox(from: Point, to: Point): Box {
  const faces = DIRECTIONS.map((direction) => {
    const [x, y, z] = directionVector(direction);
    const axis = x ? 0 : y ? 1 : 2;
    const isFlush = x + y + z > 0 ? to[axis] === 16 : from[axis] === 0;
    return [direction, 0, isFlush ? direction : null, false, 0] as const;
  });
  return { from, to, faces };
}

export function sideOf(direction: Direction): Position {
  return SIDES[DIRECTIONS.indexOf(direction)] as Position;
}

export function opposite(direction: Direction): Direction {
  const isUpOrDown = direction === "up" || direction === "down";
  return turned(direction, isUpOrDown ? { x: 2 } : { y: 2 });
}

function cornersOf(direction: Direction, { from, to, tilt }: Box): Point[] {
  const ends = [from, to];
  return CORNERS[direction].map((corner) => {
    const point = mapPoint(
      corner,
      (end, axis) => (ends[end]?.[axis] ?? 0) / 16,
    );
    return tilt ? tilted(point, tilt) : point;
  });
}

function tilted(
  point: Point,
  { origin, axis, angle, stretch }: NonNullable<Box["tilt"]>,
): Point {
  const radians = (angle * Math.PI) / 180;
  const size = stretch ? 1 / Math.cos(radians) : 1;
  const [cos, sin] = [Math.cos(radians) * size, Math.sin(radians) * size];
  const [x, y, z] = mapPoint(point, (end, i) => end - (origin[i] ?? 0) / 16);
  const around: Record<typeof axis, Point> = {
    x: [x, y * cos - z * sin, y * sin + z * cos],
    y: [x * cos + z * sin, y, z * cos - x * sin],
    z: [x * cos - y * sin, x * sin + y * cos, z],
  };
  return mapPoint(around[axis], (end, i) => end + (origin[i] ?? 0) / 16);
}

function turnedPoint(point: Point, turn: Turn): Point {
  const fromMiddle = mapPoint(point, (end) => end - 0.5);
  return mapPoint(turnedVector(fromMiddle, turn), (end) => end + 0.5);
}

// A quarter around x takes up to north, and then one around y takes north to
// east, as in the game's block states.
function turnedVector(vector: Point, turn: Turn): Point {
  let [x, y, z] = vector;
  for (let i = 0; i < (turn.x ?? 0); i++) [y, z] = [z, -y];
  for (let i = 0; i < (turn.y ?? 0); i++) [x, z] = [-z, x];
  return [x, y, z];
}

function turned(direction: Direction, turn: Turn): Direction {
  const [x, y, z] = turnedVector(directionVector(direction), turn);
  const i = SIDES.findIndex((s) => s.x === x && s.y === y && s.z === z);
  return DIRECTIONS[i] ?? direction;
}

function directionVector(direction: Direction): Point {
  const { x, y, z } = sideOf(direction);
  return [x, y, z];
}

/** The piece of a picture that a face covers, if the picture lay over the side. */
export function pieceOver(direction: Direction, { from, to }: Box): number[] {
  const [x0, y0, z0] = from;
  const [x1, y1, z1] = to;
  switch (direction) {
    case "up":
      return [x0, z0, x1, z1];
    case "down":
      return [x0, 16 - z1, x1, 16 - z0];
    case "north":
      return [16 - x1, 16 - y1, 16 - x0, 16 - y0];
    case "south":
      return [x0, 16 - y1, x1, 16 - y0];
    case "west":
      return [z0, 16 - y1, z1, 16 - y0];
    case "east":
      return [16 - z1, 16 - y1, 16 - z0, 16 - y0];
  }
}

function turnedPicture(piece: readonly number[], quarters: number): Quad["uv"] {
  const [left = 0, top = 0, right = 1, bottom = 1] = piece.map((n) => n / 16);
  const around = [
    [left, top],
    [left, bottom],
    [right, bottom],
    [right, top],
  ] as const;
  return around.map((_, i) => around[(i + quarters) % 4] ?? around[0]);
}

// Turns each picture back around its middle by as much as the block turned it,
// so that the planks of a staircase run the same way whichever way it faces.
function upright(uv: Quad["uv"], direction: Direction, turn: Turn): Quad["uv"] {
  const from = pictureAxes(direction);
  const to = pictureAxes(turned(direction, turn));
  const across = turnedVector(from.across, turn);
  const down = turnedVector(from.down, turn);
  return uv.map(([u, v]) => {
    const along = (axis: Point) =>
      0.5 + (u - 0.5) * dot(across, axis) + (v - 0.5) * dot(down, axis);
    return [along(to.across), along(to.down)];
  });
}

/** Which way a picture's width and height run on one side of a block. */
function pictureAxes(direction: Direction): { across: Point; down: Point } {
  const [topLeft = PLAIN, bottomLeft = PLAIN, , topRight = PLAIN] =
    CORNERS[direction];
  const fromTopLeft = (to: Point) =>
    mapPoint(to, (end, axis) => end - (topLeft[axis] ?? 0));
  return { across: fromTopLeft(topRight), down: fromTopLeft(bottomLeft) };
}

function dot(a: Point, b: Point): number {
  return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

export function mapPoint(
  point: Point,
  change: (end: number, axis: 0 | 1 | 2) => number,
): Point {
  return [change(point[0], 0), change(point[1], 1), change(point[2], 2)];
}

function corners(ends: string): readonly Point[] {
  return ends.split(" ").map((corner) => {
    const [x = 0, y = 0, z = 0] = [...corner].map(Number);
    return [x, y, z];
  });
}
