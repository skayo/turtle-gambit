import type { Rules } from "./block-rules.ts";
import type { Box, Patch, Tile } from "./shape.ts";

/** A picture that moves. Its frames are as wide as the tile that names it. */
export type Animation = {
  /** In the order they show, each for some of the game's ticks. */
  frames: readonly (readonly [column: number, row: number, ticks: number])[];
  /** Each frame turns into the next one bit by bit. */
  fades?: true;
};

/** The tiles of a liquid, such as water. */
export type LiquidPictures = {
  still: number;
  flowing: number;
  isTinted: boolean;
};

/**
 * What `npm run textures` writes about the pack. Blocks share most of their
 * rules, models, and shapes, so each of those is kept once in a list, and the
 * rest names it by its number.
 */
export type PackIndex = {
  /** The game's name for an item or block, where its ID doesn't spell it. */
  names: Record<string, string>;
  /** Each flat item's picture, on the sheet of items. */
  items: Record<string, Tile>;
  /** The model of each item that looks like a small block, and how it's turned. */
  blockItems: Record<string, readonly [model: number, y: number, x?: number]>;
  /** The models of what a turtle carries, apart from flat items. */
  upgrades: Record<string, { left: number; right: number }>;
  /** Each block's rules, and then the models that those number from 0. */
  blocks: Record<string, readonly [rules: number, ...models: number[]]>;
  /**
   * The blocks that join up into a network, such as Refined Storage's. A cable
   * among them reaches toward the others with an arm, whose model points north.
   */
  joining: Record<string, { arm?: number }>;
  rules: readonly Rules[];
  /** A shape, and then the tiles that its faces number from 0. */
  models: readonly (readonly [shape: number, ...tiles: number[]])[];
  shapes: readonly (readonly (Box | Patch)[])[];
  tiles: readonly Tile[];
  animations: readonly Animation[];
  /** The blocks that are a liquid, which have no rules or models. */
  liquids: Readonly<Record<string, LiquidPictures>>;
};

export const NO_PACK: PackIndex = {
  names: {},
  items: {},
  blockItems: {},
  upgrades: {},
  blocks: {},
  joining: {},
  rules: [],
  models: [],
  shapes: [],
  tiles: [],
  animations: [],
  liquids: {},
};
