/**
 * What the map draws after every solid block, from first to last. Whatever is
 * see through shows only what was drawn before it.
 */
export const ORDER = {
  /** Water and glass. */
  clearBlocks: 0,
  toDig: 1,
  /** How near each planned block is, so that none shows through another. */
  nearestPlanned: 2,
  planned: 3,
  outlines: 4,
  middleChunk: 5,
  /** Each turtle has a few layers of its own. */
  turtles: 6,
} as const;
