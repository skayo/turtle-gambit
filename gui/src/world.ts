// Minecraft and three.js share these axes: x grows east, y up, and z south.
export type Position = { x: number; y: number; z: number };

/** A block as a turtle sees it, such as a furnace that's lit and faces north. */
export type Block = {
  name: string;
  state: Readonly<Record<string, string | number | boolean | null>>;
};

export type Facing = "north" | "east" | "south" | "west";

/** The height of the first open space over the sea. */
export const SEA_LEVEL = 63;

export const UP: Position = { x: 0, y: 1, z: 0 };
export const DOWN: Position = { x: 0, y: -1, z: 0 };

export const AHEAD: Record<Facing, Position> = {
  north: { x: 0, y: 0, z: -1 },
  east: { x: 1, y: 0, z: 0 },
  south: { x: 0, y: 0, z: 1 },
  west: { x: -1, y: 0, z: 0 },
};

export const SIDES: readonly Position[] = [UP, DOWN, ...Object.values(AHEAD)];

const CLOCKWISE: readonly Facing[] = ["north", "east", "south", "west"];

export function turnedRight(facing: Facing, quarters: number): Facing {
  const index = (CLOCKWISE.indexOf(facing) + quarters) % CLOCKWISE.length;
  return CLOCKWISE[index] ?? facing;
}

export function plus(a: Position, b: Position): Position {
  return { x: a.x + b.x, y: a.y + b.y, z: a.z + b.z };
}

/** The fewest moves between two positions, since a turtle never moves diagonally. */
export function movesBetween(a: Position, b: Position): number {
  return Math.abs(a.x - b.x) + Math.abs(a.y - b.y) + Math.abs(a.z - b.z);
}

export function keyOf({ x, y, z }: Position): string {
  return `${x},${y},${z}`;
}
