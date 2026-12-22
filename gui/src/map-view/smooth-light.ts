import { across, isFlush } from "../block-shapes.ts";
import { type Direction, type Quad, sideOf } from "../shape.ts";
import { type Position, plus } from "../world.ts";
import { MOST_LIGHT } from "./light-kinds.ts";
import {
  DARK,
  type LightAround,
  lampsIn,
  skyIn,
  waterIn,
} from "./seen-light.ts";

/** The light on a corner of a face, as a mesh keeps it. */
export type CornerLight = readonly [lamps: number, sky: number, water: number];

export const IN_DAYLIGHT: CornerLight = [0, 1, 0];

const [X, Y, Z] = [
  { x: 1, y: 0, z: 0 },
  { x: 0, y: 1, z: 0 },
  { x: 0, y: 0, z: 1 },
];

/** Which ways a side of a block runs, in the order of `across`. */
export function axesOf(side: Direction): readonly [Position, Position] {
  const toward = sideOf(side);
  return toward.x ? [Z, Y] : toward.y ? [X, Z] : [X, Y];
}

/** A place in the layer in front of a face, so many blocks across from it. */
export function beside(
  front: Position,
  [one, other]: readonly [Position, Position],
  a: number,
  b: number,
): Position {
  return {
    x: front.x + one.x * a + other.x * b,
    y: front.y + one.y * a + other.y * b,
    z: front.z + one.z * a + other.z * b,
  };
}

/** What there is at each corner of the whole side of a block, in this order. */
export type AtCorners = readonly [number, number, number, number];
const CORNERS = [
  [-1, -1],
  [1, -1],
  [-1, 1],
  [1, 1],
] as const;

export function atCorners(
  of: (a: -1 | 1, b: -1 | 1) => number,
): [number, number, number, number] {
  return CORNERS.map(([a, b]) => of(a, b)) as [number, number, number, number];
}

/** What each corner of a face has, which lies somewhere between those of its side. */
export function overSide(quad: Quad, [a, b, c, d]: AtCorners): number[] {
  return sharesOf(quad).map(
    ([ofA, ofB, ofC, ofD]) => a * ofA + b * ofB + c * ofC + d * ofD,
  );
}

// The same few faces come again all over the map.
const known = new WeakMap<Quad, readonly AtCorners[]>();

function sharesOf(quad: Quad): readonly AtCorners[] {
  const shares =
    known.get(quad) ??
    quad.corners.map((corner): AtCorners => {
      const [u, v] = across(quad.direction, corner).map((share) =>
        Math.min(Math.max(share, 0), 1),
      ) as [number, number];
      return [(1 - u) * (1 - v), u * (1 - v), (1 - u) * v, u * v];
    });
  known.set(quad, shares);
  return shares;
}

/**
 * The light on each corner of a face. As in the game, a corner of a block is as
 * bright as the average of the four places that meet there, and those that no
 * light gets into count as much as the darkest of the others.
 */
export function smoothLight(
  quad: Quad,
  cell: Position,
  around: LightAround,
): CornerLight[] {
  const front = isFlush(quad) ? plus(cell, sideOf(quad.direction)) : cell;
  const middle = around.packedIn(front);
  const axes = axesOf(quad.direction);
  const lightAt = (a: number, b: number) =>
    around.packedAt(beside(front, axes, a, b));
  const [left, right] = [lightAt(-1, 0), lightAt(1, 0)];
  const [low, high] = [lightAt(0, -1), lightAt(0, 1)];
  const lit = CORNERS.map(([a, b]) => {
    const one = a < 0 ? left : right;
    const other = b < 0 ? low : high;
    const isHidden = one === DARK && other === DARK;
    return averageOf(middle, one, other, isHidden ? DARK : lightAt(a, b));
  });
  const [lamps, sky, water] = [lampsIn, skyIn, waterIn].map((_, of) =>
    overSide(quad, lit.map((corner) => corner[of]) as unknown as AtCorners),
  ) as [number[], number[], number[]];
  return quad.corners.map((_, i) => [
    lamps[i] ?? 0,
    sky[i] ?? 0,
    water[i] ?? 0,
  ]);
}

/** The light on a face that shows it evenly. */
export function evenLight(
  quad: Quad,
  cell: Position,
  around: LightAround,
): CornerLight {
  const front = isFlush(quad) ? plus(cell, sideOf(quad.direction)) : cell;
  const light = around.packedIn(front);
  return [
    lampsIn(light) / MOST_LIGHT,
    skyIn(light) / MOST_LIGHT,
    waterIn(light),
  ];
}

/** What four places have on average, the first of which is never dark. */
function averageOf(a: number, b: number, c: number, d: number): CornerLight {
  const [e, f, g] = [b, c, d].map((light) => (light === DARK ? 0 : light)) as [
    number,
    number,
    number,
  ];
  const wet = (light: number) => waterIn(light === DARK ? a : light);
  return [
    raised(lampsIn(a), lampsIn(e), lampsIn(f), lampsIn(g)) / MOST_LIGHT,
    raised(skyIn(a), skyIn(e), skyIn(f), skyIn(g)) / MOST_LIGHT,
    (wet(a) + wet(b) + wet(c) + wet(d)) / 4,
  ];
}

/** The average of four levels, of which none counts for less than the least above 0. */
function raised(a: number, b: number, c: number, d: number): number {
  if (!(a || b || c || d)) return 0;
  const most = MOST_LIGHT;
  const least = Math.min(a || most, b || most, c || most, d || most);
  return ((a || least) + (b || least) + (c || least) + (d || least)) / 4;
}
