import { type Point, rgb } from "./shape.ts";
import type { Block } from "./world.ts";

// The game ships some pictures in gray and colors them in by biome. A turtle
// can't tell the biome, so these are the colors of plains.
const GRASS = rgb(0x91bd59);
const FOLIAGE = rgb(0x77ab2f);
const WATER = rgb(0x3f76e4);

const FIXED: Record<string, Point> = {
  "minecraft:birch_leaves": rgb(0x80a755),
  "minecraft:spruce_leaves": rgb(0x619961),
  "minecraft:lily_pad": rgb(0x208030),
  "minecraft:attached_melon_stem": rgb(0xe0c71c),
  "minecraft:attached_pumpkin_stem": rgb(0xe0c71c),
};

const DYES: Record<string, Point> = {
  white: rgb(0xf9fffe),
  orange: rgb(0xf9801d),
  magenta: rgb(0xc74ebd),
  light_blue: rgb(0x3ab3da),
  yellow: rgb(0xfed83d),
  lime: rgb(0x80c71f),
  pink: rgb(0xf38baa),
  gray: rgb(0x474f52),
  light_gray: rgb(0x9d9d97),
  cyan: rgb(0x169c9c),
  purple: rgb(0x8932b8),
  blue: rgb(0x3c44aa),
  brown: rgb(0x835432),
  green: rgb(0x5e7c16),
  red: rgb(0xb02e26),
  black: rgb(0x1d1d21),
};

const XYCHORIUM: Record<string, Point> = {
  blue: rgb(0x1164ff),
  green: rgb(0x00ff00),
  red: rgb(0xff0000),
  dark: rgb(0x1e1e1e),
  light: rgb(0xffffff),
};

/** The color of a block's gray pictures. */
export function tintOf({ name, state }: Block): Point {
  const [, dye = ""] = /:(\w+?)(_wall)?_banner$/.exec(name) ?? [];
  const [, crystal = ""] = /^xycraft_\w+:\w+_(\w+)$/.exec(name) ?? [];
  const fixed = FIXED[name] ?? DYES[dye] ?? XYCHORIUM[crystal];
  if (fixed) return fixed;
  if (name === "minecraft:redstone_wire") return wire(Number(state.power ?? 0));
  if (/_stem$/.test(name) && "age" in state) return stem(Number(state.age));
  if (/water|bubble_column/.test(name)) return WATER;
  if (/leaves|vine/.test(name)) return FOLIAGE;
  if (/grass|fern|sugar_cane|petals/.test(name)) return GRASS;
  return [1, 1, 1];
}

function wire(power: number): Point {
  const share = power / 15;
  return [
    share * 0.6 + (power > 0 ? 0.4 : 0.3),
    Math.max(share * share * 0.7 - 0.5, 0),
    Math.max(share * share * 0.6 - 0.7, 0),
  ];
}

function stem(age: number): Point {
  return [(age * 32) / 255, (255 - age * 8) / 255, (age * 4) / 255];
}
