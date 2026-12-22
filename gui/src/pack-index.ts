import type { Rules } from "./block-rules.ts";
import type { Joins } from "./seamless.ts";
import type { Box, Patch, Point, Tile } from "./shape.ts";
import type { Block } from "./world.ts";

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

/** A block that Botany Pots shows inside a pot, shrunk to 5/8 of its size. */
export type InPot = {
  block: string;
  state: Block["state"];
  /** How large it is instead, next to a whole block. */
  scale?: Point;
  /** How much higher it stands, next to its own height. */
  lift?: number;
  /** How many quarters it's turned around x, as in a block's rules. */
  x?: number;
  /** Only its top shows. */
  onlyTop?: true;
};

/**
 * A model's picture, as the number of its tile. One that joins up with the
 * blocks beside it also has the numbers of what it shows then, and of the rule.
 */
export type ModelPicture =
  | number
  | readonly [tile: number, seamless: number, joins: number];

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
   * The network that a block joins up with others of, such as Refined Storage's.
   * The rules of a block with arms, such as a cable, also go by the sides where
   * it joins another, which are properties such as joined_north.
   */
  joining: Record<string, { network: string; hasArms?: true }>;
  /** The blocks that the game shows nothing of, such as light without a lamp. */
  invisible: readonly string[];
  /** What a pot shows for the items in it, from the soil up. */
  pots: {
    soils: Readonly<Record<string, InPot>>;
    plants: Readonly<Record<string, readonly InPot[]>>;
  };
  /** The color of a block's gray pictures, where the pack's settings say it. */
  tints: Readonly<Record<string, number>>;
  rules: readonly Rules[];
  /** A shape, and then the pictures that its faces number from 0. */
  models: readonly (readonly [shape: number, ...pictures: ModelPicture[]])[];
  /** The tiles of each picture that joins up, as `Seamless` counts them. */
  seamless: readonly (readonly number[])[];
  joins: readonly Joins[];
  shapes: readonly (readonly (Box | Patch)[])[];
  tiles: readonly Tile[];
  animations: readonly Animation[];
  /** The blocks that are a liquid, which have no rules or models. */
  liquids: Readonly<Record<string, LiquidPictures>>;
  /**
   * The sun, on the sheet of blocks, and the clouds from north to south. In each
   * row a # is a piece of cloud, and a space is a gap.
   */
  sky?: { sun: Tile; clouds: readonly string[] };
};

export const NO_PACK: PackIndex = {
  names: {},
  items: {},
  blockItems: {},
  upgrades: {},
  blocks: {},
  joining: {},
  invisible: [],
  pots: { soils: {}, plants: {} },
  tints: {},
  rules: [],
  models: [],
  seamless: [],
  joins: [],
  shapes: [],
  tiles: [],
  animations: [],
  liquids: {},
};
