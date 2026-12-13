import { isIn, type Region } from "../region.ts";
import type { Position } from "../world.ts";

const AXES = ["x", "y", "z"] as const;
type Axis = (typeof AXES)[number];

/**
 * The edges of some regions as one body, so that there's none where two of them
 * touch. Each edge is two points, as the numbers that three.js takes.
 */
export function edgesOf(regions: readonly Region[]): number[] {
  const cuts = {
    x: cutsAlong("x", regions),
    y: cutsAlong("y", regions),
    z: cutsAlong("z", regions),
  };
  const isFilled = (place: Position) =>
    regions.some((region) => isIn(region, place));
  return AXES.flatMap((axis) => edgesAlong(axis, cuts, isFilled));
}

/** Where a region starts or ends along an axis, in order. */
function cutsAlong(axis: Axis, regions: readonly Region[]): number[] {
  const ends = regions.flatMap(({ low, high }) => [low[axis], high[axis] + 1]);
  return [...new Set(ends)].sort((a, b) => a - b);
}

function edgesAlong(
  axis: Axis,
  cuts: Record<Axis, readonly number[]>,
  isFilled: (place: Position) => boolean,
): number[] {
  const [one, other] = AXES.filter((each) => each !== axis) as [Axis, Axis];
  const at = (along: number, a: number, b: number) =>
    ({ [axis]: along, [one]: a, [other]: b }) as Position;
  const ends: number[] = [];
  for (const a of cuts[one])
    for (const b of cuts[other]) {
      let start: number | undefined;
      for (const along of cuts[axis]) {
        // Going around the edge, so that the first and the third lie across it.
        const around = [
          isFilled(at(along, a - 1, b - 1)),
          isFilled(at(along, a, b - 1)),
          isFilled(at(along, a, b)),
          isFilled(at(along, a - 1, b)),
        ];
        const filled = around.filter(Boolean).length;
        const isAcross = filled === 2 && around[0] === around[2];
        const isEdge = filled % 2 === 1 || isAcross;
        if (isEdge) {
          start ??= along;
        } else if (start !== undefined) {
          for (const end of [start, along]) {
            const { x, y, z } = at(end, a, b);
            ends.push(x - 0.5, y - 0.5, z - 0.5);
          }
          start = undefined;
        }
      }
    }
  return ends;
}
