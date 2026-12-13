import { Ray, Vector3 } from "three";
import type { Quad } from "../shape.ts";
import type { Position } from "../world.ts";

/** The view shows nothing closer than this. */
export const NEAREST = 0.05;

const AXES = ["x", "y", "z"] as const;

/** The cells a ray passes through, in order, starting with the one it's in. */
export function* cellsAlong(
  { x, y, z }: Vector3,
  toward: Vector3,
  reach: number,
): Generator<Position> {
  const from = { x, y, z };
  const cell = { x: Math.round(x), y: Math.round(y), z: Math.round(z) };
  const crossings = AXES.map((axis) => {
    const speed = Math.abs(toward[axis]);
    const step = Math.sign(toward[axis]);
    const toSide = 0.5 + step * (cell[axis] - from[axis]);
    return {
      axis,
      step,
      between: 1 / speed,
      next: speed ? toSide / speed : Infinity,
    };
  });

  yield { ...cell };
  while (true) {
    const crossing = crossings.reduce((a, b) => (b.next < a.next ? b : a));
    if (crossing.next > reach) return;
    cell[crossing.axis] += crossing.step;
    crossing.next += crossing.between;
    yield { ...cell };
  }
}

/** Whether the front of a face of the block in a cell shows along a ray. */
export function meets(
  from: Vector3,
  toward: Vector3,
  { x, y, z }: Position,
  { corners }: Quad,
): boolean {
  const lowCorner = new Vector3(x - 0.5, y - 0.5, z - 0.5);
  const ray = new Ray(from.clone().sub(lowCorner), toward);
  const [a, b, c, d] = corners.map((corner) => new Vector3(...corner));
  if (!a || !b || !c || !d) return false;
  const met = new Vector3();
  const isMet =
    ray.intersectTriangle(a, b, c, true, met) ??
    ray.intersectTriangle(a, c, d, true, met);
  return isMet !== null && met.distanceTo(ray.origin) > NEAREST;
}
