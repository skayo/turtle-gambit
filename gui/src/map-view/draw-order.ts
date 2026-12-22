/**
 * What the map draws from first to last, with every solid block at 0. Whatever is
 * see through shows only what was drawn before it.
 */
export const ORDER = {
  /** Before the blocks that it hides. */
  seaEnd: -2,
  /** Clouds over the eye, which show through water and glass. */
  cloudsAbove: -1,
  /** Water and glass. */
  clearBlocks: 0,
  /** Around lamps, over every block but nothing that people put on the map. */
  glow: 1,
  toDig: 1,
  /** How near each planned block is, so that none shows through another. */
  nearestPlanned: 2,
  planned: 3,
  outlines: 4,
  middleChunk: 5,
  baseEdge: 5,
  /** Each turtle has a few layers of its own. */
  turtles: 6,
  /** Clouds under the eye. */
  cloudsBelow: 20,
} as const;
