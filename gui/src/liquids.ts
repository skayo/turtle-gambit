import {
  type Point,
  plainBox,
  type Quad,
  quadsOf,
  sideOf,
  type Tile,
  WHITE,
  WHOLE_BLOCK,
} from "./shape.ts";
import { AHEAD } from "./world.ts";

/** The liquid in a block's space. */
export type Liquid = {
  name: string;
  /** From 8 at its source to 1 where it runs out. It's as many ninths high. */
  amount: number;
  still: Tile;
  flowing: Tile;
  color: Point;
};

/**
 * How much of a liquid there is so many blocks east, up, and south of its own
 * space. It's 0 in open space, and undefined in a wall.
 */
export type AmountAt = (x: number, y: number, z: number) => number | undefined;

const MOST = 8;
const WHOLE = 9;
// Keeps its sides off those of a slab in the same space, where both would flicker.
const ROOM = 1 / 1024;

const SPACE = quadsOf([plainBox(...WHOLE_BLOCK)], [WHITE]);

/**
 * The faces of a liquid, shaped as the game does. Its top leans toward where it
 * flows, and there are none where it meets more of itself.
 */
export function liquidFaces(liquid: Liquid, amountAt: AmountAt): Quad[] {
  const { still, flowing, color } = liquid;
  const sides = SPACE.filter(({ direction }) => {
    const { x, y, z } = sideOf(direction);
    return !amountAt(x, y, z);
  });
  if (sides.length === 0) return [];

  const heights = [-1, 1].map((x) =>
    [-1, 1].map((z) => heightAt(amountAt, x, z)),
  );
  const flow = flowOf(amountAt);

  return sides.flatMap((side) => {
    const corners = side.corners.map(
      ([x, y, z]): Point => [x, y * (heights[x]?.[z] ?? 0), z],
    );
    const face = {
      ...side,
      corners: corners.map((corner) => pulledIn(corner, side)),
      color,
      // Sodium, which draws the pack's blocks, darkens only water in corners.
      staysBright: liquid.name !== "minecraft:water",
    };
    switch (side.direction) {
      case "down":
        return [{ ...face, tile: still }];
      case "up": {
        const reachesTop = corners.every(([, y]) => y === 1);
        return fromBothSides({
          ...face,
          tile: flow ? flowing : still,
          uv: flow ? corners.map((c) => downstream(c, flow)) : side.uv,
          hiddenFrom: reachesTop ? "up" : null,
        });
      }
      default:
        // Its flowing picture is as wide and high as two blocks.
        return fromBothSides({
          ...face,
          tile: flowing,
          uv: corners.map(([, y], i) => [
            (side.uv[i]?.[0] ?? 0) / 2,
            (1 - y) / 2,
          ]),
        });
    }
  });
}

/** How high it stands at a corner, where it meets up to three other spaces. */
function heightAt(amountAt: AmountAt, x: number, z: number): number {
  const ninthsAt = (x: number, z: number) => {
    const amount = amountAt(x, 0, z);
    return amount && amountAt(x, 1, z) ? WHOLE : amount;
  };
  const beside = [ninthsAt(x, 0), ninthsAt(0, z)];
  const across = beside.some(Boolean) ? ninthsAt(x, z) : undefined;
  const around = [ninthsAt(0, 0), ...beside, across].filter(
    (ninths) => ninths !== undefined,
  );
  if (around.includes(WHOLE)) return 1;

  // The game lets a source outweigh what flows around it.
  let [sum, count] = [0, 0];
  for (const ninths of around) {
    const weight = ninths === MOST ? 10 : 1;
    sum += ninths * weight;
    count += weight;
  }
  return sum / count / WHOLE;
}

type Flow = { x: number; z: number };

/** Which way it flows, toward where there's less of it or over an edge. */
function flowOf(amountAt: AmountAt): Flow | undefined {
  const own = amountAt(0, 0, 0) ?? 0;
  const flow = { x: 0, z: 0 };
  for (const { x, z } of Object.values(AHEAD)) {
    const beside = amountAt(x, 0, z);
    const below = beside === 0 ? amountAt(x, -1, z) : undefined;
    const drop = beside ? own - beside : below ? own - below + MOST : 0;
    flow.x += x * drop;
    flow.z += z * drop;
  }
  return flow.x || flow.z ? flow : undefined;
}

/** Where a corner of the top is on the flowing picture, turned downstream. */
function downstream([x, , z]: Point, flow: Flow): [number, number] {
  const length = 2 * Math.hypot(flow.x, flow.z);
  const [right, down] = [x - 0.5, z - 0.5];
  return [
    0.5 + (right * flow.z - down * flow.x) / length,
    0.5 + (right * flow.x + down * flow.z) / length,
  ];
}

function pulledIn([x, y, z]: Point, { direction }: Quad): Point {
  const out = sideOf(direction);
  return [x - out.x * ROOM, y - out.y * ROOM, z - out.z * ROOM];
}

/** A face that also shows from inside the liquid. */
function fromBothSides(face: Quad): Quad[] {
  const { corners, uv } = face;
  return [
    face,
    { ...face, corners: corners.toReversed(), uv: uv.toReversed() },
  ];
}
