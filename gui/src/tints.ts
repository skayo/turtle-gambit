import type { Point } from "./shape.ts";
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

/** The color of a block's gray pictures. */
export function tintOf({ name, state }: Block): Point {
  const fixed = FIXED[name];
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

function rgb(hex: number): Point {
  return [(hex >> 16) / 255, ((hex >> 8) & 255) / 255, (hex & 255) / 255];
}
