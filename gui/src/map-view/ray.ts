import type { Vector3 } from "three";
import type { Position } from "../world.ts";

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
