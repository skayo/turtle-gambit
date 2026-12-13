import type { Position } from "./world.ts";

/** Every place between two corners, themselves included. */
export type Region = { low: Position; high: Position };

export function isIn({ low, high }: Region, { x, y, z }: Position): boolean {
  return (
    low.x <= x &&
    x <= high.x &&
    low.y <= y &&
    y <= high.y &&
    low.z <= z &&
    z <= high.z
  );
}

/** What two regions have in common, which holds no place if they're apart. */
export function overlapOf(a: Region, b: Region): Region {
  const low = {
    x: Math.max(a.low.x, b.low.x),
    y: Math.max(a.low.y, b.low.y),
    z: Math.max(a.low.z, b.low.z),
  };
  const high = {
    x: Math.min(a.high.x, b.high.x),
    y: Math.min(a.high.y, b.high.y),
    z: Math.min(a.high.z, b.high.z),
  };
  return { low, high };
}

export function* placesIn({ low, high }: Region): Generator<Position> {
  for (let x = low.x; x <= high.x; x++)
    for (let y = low.y; y <= high.y; y++)
      for (let z = low.z; z <= high.z; z++) yield { x, y, z };
}

/** The smallest region that holds some others, if there are any. */
export function boundsOf(regions: readonly Region[]): Region | undefined {
  const [first, ...others] = regions;
  return (
    first &&
    others.reduce<Region>(
      ({ low, high }, region) => ({
        low: {
          x: Math.min(low.x, region.low.x),
          y: Math.min(low.y, region.low.y),
          z: Math.min(low.z, region.low.z),
        },
        high: {
          x: Math.max(high.x, region.high.x),
          y: Math.max(high.y, region.high.y),
          z: Math.max(high.z, region.high.z),
        },
      }),
      first,
    )
  );
}
