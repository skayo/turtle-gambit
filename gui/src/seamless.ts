import { holds, type When } from "./block-rules.ts";
import {
  opposite,
  type Point,
  type Quad,
  sideNearest,
  sideOf,
  type Tile,
} from "./shape.ts";
import type { Block, Position } from "./world.ts";

/**
 * Which blocks a block joins up with, such as glass with more glass, so that no
 * frame shows between them.
 */
export type Joins =
  | "same state"
  /** The same block, with the same values of these properties. */
  | { same: readonly string[] }
  | { block: string; when?: When }
  /** Only toward some of the places in AROUND, with a bit for each. */
  | { toward: number }
  | { any: readonly Joins[] }
  | { every: readonly Joins[] }
  | { not: Joins }
  /** Unless what covers that block's face joins as well. */
  | { uncovered: Joins };

/** What a face shows once its block joins up, and with which blocks it does. */
export type Seamless = {
  /**
   * Of 5 pictures, each quarter of the face shows one: for a quarter that joins
   * nothing, all around, up or down, to a side, or both of those but not the
   * corner between. Of more, the face shows a single one. There are 16, for the
   * first four bits of AROUND, or as many as WAYS, in that order.
   */
  tiles: readonly Tile[];
  joins: Joins;
};

type BlockAt = (from: Position) => Block | null | undefined;

/** The places around a face, clockwise from its picture's top, corners last. */
export const AROUND = [
  [0, 1],
  [1, 0],
  [0, -1],
  [-1, 0],
  [1, 1],
  [1, -1],
  [-1, -1],
  [-1, 1],
] as const;
const SIDES = 4;
const HERE: Position = { x: 0, y: 0, z: 0 };

/** The sides that each corner is between. */
const besideCorner = (corner: number) =>
  (1 << (corner - SIDES)) | (1 << ((corner - SIDES + 1) % SIDES));

/** Every way to join up, where a corner counts only if both sides beside it do. */
export const WAYS = [...Array(1 << AROUND.length).keys()].filter((way) =>
  AROUND.every((_, i) => {
    const isJoinedCorner = i >= SIDES && way & (1 << i);
    return !isJoinedCorner || (way & besideCorner(i)) === besideCorner(i);
  }),
);

/** The quarters of a picture, in the order of the corners in AROUND. */
const QUARTERS = [
  [0.5, 0],
  [0.5, 0.5],
  [0, 0.5],
  [0, 0],
] as const;

/** A face as it shows beside these blocks, which are counted from its own. */
export function joinedUp(quad: Quad, blockAt: BlockAt): readonly Quad[] {
  if (!quad.seamless) return [quad];
  const { seamless, ...plain } = quad;
  const own = blockAt(HERE);
  const axes = pictureAxes(quad);
  if (!axes || !own) return [quad];

  const way = wayToJoin(quad, axes, seamless.joins, own, blockAt);
  const { tiles } = seamless;
  if (tiles.length !== 5) {
    const tile = tiles[tiles.length === 16 ? way % 16 : WAYS.indexOf(way)];
    return [{ ...plain, tile: tile ?? quad.tile }];
  }
  const pictures = QUARTERS.map((_, i) => tiles[pictureOfQuarter(way, i)]);
  const [first] = pictures;
  if (pictures.every((picture) => picture === first)) {
    return [{ ...plain, tile: first ?? quad.tile }];
  }
  return QUARTERS.flatMap((quarter, i) => {
    const piece = pieceOf(plain, axes, quarter);
    return piece ? [{ ...piece, tile: pictures[i] ?? quad.tile }] : [];
  });
}

type PictureAxes = { across: Point; down: Point };

/** How far a picture's width and height reach on a face, if it lies straight. */
function pictureAxes({ corners, uv }: Quad): PictureAxes | undefined {
  const [from, one, , other] = corners;
  const [fromUv, oneUv, , otherUv] = uv;
  if (!from || !one || !other || !fromUv || !oneUv || !otherUv) return;
  const [a, b] = [oneUv[0] - fromUv[0], oneUv[1] - fromUv[1]];
  const [c, d] = [otherUv[0] - fromUv[0], otherUv[1] - fromUv[1]];
  const size = a * d - b * c;
  if (Math.abs(size) < 1e-6) return;
  const along = (ofOne: number, ofOther: number) =>
    mapAxes(
      (axis) =>
        ((one[axis] - from[axis]) * ofOne +
          (other[axis] - from[axis]) * ofOther) /
        size,
    );
  return { across: along(d, -b), down: along(-c, a) };
}

/** The places around a face where its block joins up, with a bit for each. */
function wayToJoin(
  { direction }: Quad,
  axes: PictureAxes,
  joins: Joins,
  own: Block,
  blockAt: BlockAt,
): number {
  const right = sideOf(sideNearest(axes.across));
  const up = sideOf(opposite(sideNearest(axes.down)));
  const front = sideOf(direction);
  return AROUND.reduce((way, [a, b], i) => {
    const beside = i < SIDES ? 0 : besideCorner(i);
    if ((way & beside) !== beside) return way;
    const next = {
      x: right.x * a + up.x * b,
      y: right.y * a + up.y * b,
      z: right.z * a + up.z * b,
    };
    const over = {
      x: next.x + front.x,
      y: next.y + front.y,
      z: next.z + front.z,
    };
    const isJoined = joinsWith(joins, own, blockAt(next), i, () =>
      blockAt(over),
    );
    return isJoined ? way | (1 << i) : way;
  }, 0);
}

function joinsWith(
  joins: Joins,
  own: Block,
  other: Block | null | undefined,
  place: number,
  over: () => Block | null | undefined,
): boolean {
  if (!other) return false;
  const holdsFor = (part: Joins) => joinsWith(part, own, other, place, over);
  if (joins === "same state") {
    const properties = Object.keys({ ...own.state, ...other.state });
    return holdsFor({ same: properties });
  }
  if ("same" in joins) {
    const isSame = (name: string) => own.state[name] === other.state[name];
    return own.name === other.name && joins.same.every(isSame);
  }
  if ("block" in joins) {
    const { block, when = {} } = joins;
    return other.name === block && holds(when, other.state);
  }
  if ("toward" in joins) return Boolean(joins.toward & (1 << place));
  if ("any" in joins) return joins.any.some(holdsFor);
  if ("every" in joins) return joins.every.every(holdsFor);
  if ("not" in joins) return !holdsFor(joins.not);
  const { uncovered } = joins;
  const isCovered = () => joinsWith(uncovered, own, over(), place, () => null);
  return holdsFor(uncovered) && !isCovered();
}

function pictureOfQuarter(way: number, quarter: number): number {
  const isJoined = (place: number) => Boolean(way & (1 << place));
  const upOrDown = isJoined(quarter === 0 || quarter === 3 ? 0 : 2);
  const toSide = isJoined(quarter < 2 ? 1 : 3);
  if (upOrDown && toSide) return isJoined(SIDES + quarter) ? 1 : 4;
  return upOrDown ? 2 : toSide ? 3 : 0;
}

/** What a face shows of one quarter of its picture, if anything. */
function pieceOf(
  quad: Quad,
  { across, down }: PictureAxes,
  [left, top]: readonly [number, number],
): Quad | undefined {
  const [start] = quad.corners;
  const [startUv] = quad.uv;
  if (!start || !startUv) return;
  const within = (at: number, low: number) =>
    Math.min(Math.max(at, low), low + 0.5);
  const uv = quad.uv.map(
    ([u, v]) => [within(u, left), within(v, top)] as const,
  );
  const [first, , third] = uv;
  if (!first || !third) return;
  if (first[0] === third[0] || first[1] === third[1]) return;
  const corners = uv.map(([u, v]) =>
    mapAxes(
      (axis) =>
        start[axis] +
        across[axis] * (u - startUv[0]) +
        down[axis] * (v - startUv[1]),
    ),
  );
  return { ...quad, corners, uv };
}

function mapAxes(valueAt: (axis: 0 | 1 | 2) => number): Point {
  return [valueAt(0), valueAt(1), valueAt(2)];
}
