import {
  type Box,
  type BoxFace,
  type Direction,
  mapPoint,
  type Patch,
  type Point,
  quadsOf,
} from "../../src/shape.ts";

/** A box as the game's code lists it, measured in pixels. */
export type Part = {
  from: Point;
  size: Point;
  /** Where its sides start on the model's picture, which shows them unfolded. */
  at: readonly [x: number, y: number];
  /** It's on the next picture, and colored in. */
  isDyed?: true;
  /** It stands turned around an upright line through this point. */
  turned?: { around: Point; degrees: number };
  /** It leans, turned around a level line through this point. */
  tilted?: { around: Point; axis: "x" | "z"; degrees: number };
};

/** Where the game puts a model in a block. */
export type Placing = {
  /** Where the model's own 0, 0, 0 is. */
  origin?: Point;
  scale?: number;
  /** How large the model's picture is, if it isn't 64 pixels each way. */
  pictureWidth?: number;
  pictureHeight?: number;
};

const PIXELS = 16;
const CORNER: Point = [0, 0, 0];

/**
 * The boxes of a model that stands turned around its 0, 0, 0 by some degrees,
 * except those that lean.
 */
export function boxesOf(
  parts: readonly Part[],
  placing: Placing = {},
  degrees = 0,
  picture = 0,
): Box[] {
  const { origin = CORNER, scale = 1 } = placing;
  return parts
    .filter((part) => !part.tilted)
    .map((part) => {
      const { around, degrees: own } = part.turned ?? {
        around: CORNER,
        degrees: 0,
      };
      const middle = plus(origin, turnedBy(around, degrees), scale);
      const placed = (corner: Point) =>
        plus(middle, plus(corner, around, -1), scale);
      const angle = degrees + own;
      return {
        from: placed(part.from),
        to: placed(plus(part.from, part.size)),
        faces: facesOf(part, placing, picture),
        ...(angle !== 0 && { tilt: { origin: middle, axis: "y", angle } }),
      };
    });
}

/** The sides of the parts that lean, since a box can turn only one way. */
export function tiltedOf(
  parts: readonly Part[],
  placing: Placing = {},
  degrees = 0,
): Patch[] {
  const { origin = CORNER, scale = 1 } = placing;
  return parts.flatMap((part) => {
    const { from, size, tilted } = part;
    if (!tilted) return [];
    const box = {
      from,
      to: plus(from, size),
      faces: facesOf(part, placing, 0),
    };
    const placed = (corner: Point): Point => {
      const inPixels = mapPoint(corner, (end) => end * PIXELS);
      const leaning = tiltedBy(plus(inPixels, tilted.around, -1), tilted);
      const turned = turnedBy(plus(leaning, tilted.around), degrees);
      return mapPoint(plus(origin, turned, scale), (end) => end / PIXELS);
    };
    return quadsOf([box], []).map(({ corners, uv }) => ({
      corners: corners.map(placed),
      uv,
      tile: 0,
      tint: false,
    }));
  });
}

// The picture holds each box unfolded: its top and bottom side by side, and its
// four sides in a row under them, upside down.
function facesOf(
  { size: [width, height, depth], at: [x, y], isDyed }: Part,
  { pictureWidth = 64, pictureHeight = 64 }: Placing,
  picture: number,
): BoxFace[] {
  const [west, north, east] = [x, x + depth, x + depth + width];
  const [south, end] = [east + depth, east + depth + width];
  const [ends, sides, bottom] = [y, y + depth, y + depth + height];
  const pieces: Record<Direction, [number, number, number, number]> = {
    up: [east, sides, east + width, ends],
    down: [north, ends, east, sides],
    north: [east, bottom, north, sides],
    east: [south, bottom, east, sides],
    south: [end, bottom, south, sides],
    west: [north, bottom, west, sides],
  };
  return Object.entries(pieces)
    .filter(
      ([, [left, top, right, bottom]]) => left !== right && top !== bottom,
    )
    .map(([direction, [left, top, right, bottom]]) => [
      direction as Direction,
      isDyed ? picture + 1 : picture,
      null,
      isDyed ?? false,
      0,
      (left * 16) / pictureWidth,
      (top * 16) / pictureHeight,
      (right * 16) / pictureWidth,
      (bottom * 16) / pictureHeight,
    ]);
}

function tiltedBy(
  [x, y, z]: Point,
  { axis, degrees }: { axis: "x" | "z"; degrees: number },
): Point {
  const radians = (degrees * Math.PI) / 180;
  const [cos, sin] = [Math.cos(radians), Math.sin(radians)];
  return axis === "x"
    ? [x, y * cos - z * sin, y * sin + z * cos]
    : [x * cos - y * sin, x * sin + y * cos, z];
}

function turnedBy([x, y, z]: Point, degrees: number): Point {
  const radians = (degrees * Math.PI) / 180;
  const [cos, sin] = [Math.cos(radians), Math.sin(radians)];
  return [x * cos + z * sin, y, z * cos - x * sin];
}

function plus(a: Point, b: Point, times = 1): Point {
  return [a[0] + b[0] * times, a[1] + b[1] * times, a[2] + b[2] * times];
}
