import type { Position } from "./world.ts";

/** Every place between two corners, themselves included. */
export type Region = { low: Position; high: Position };
