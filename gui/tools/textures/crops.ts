import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { type Json, type Pack, withNamespace } from "./pack.ts";

const RIPE = 7;

// Mystical Agriculture's code colors the flowers of these in.
const ELEMENTS = {
  air: 0xdad64d,
  earth: 0x54da4d,
  water: 0x4d7eda,
  fire: 0xda4d4d,
};

/**
 * Adds the crops that a pack made up for Mystical Agriculture, each in a file of
 * this folder, and says what color each crop's flower has. A crop without a
 * model of its own shares the stem of its kind, and a gray flower.
 */
export function addCrops(pack: Pack, folder: string): Record<string, number> {
  const colors: Record<string, number> = {};
  for (const [name, color] of Object.entries(ELEMENTS)) {
    colors[blockOf(name)] = color;
  }
  for (const file of existsSync(folder) ? readdirSync(folder) : []) {
    if (!file.endsWith(".json")) continue;
    const crop: Json = JSON.parse(readFileSync(join(folder, file), "utf8"));
    const block = blockOf(file.slice(0, -".json".length));
    if (crop.color) {
      colors[block] = Number.parseInt(crop.color.replace("#", ""), 16);
    }
    if (pack.blocks.has(block)) continue;
    const [mod, kind] = withNamespace(crop.type).split(":");
    const modelAt = (age: number) =>
      age === RIPE
        ? `${crop.textures.flower}_${kind}`
        : `${mod}:block/mystical_${kind}_crop_${age}`;
    const ages = Array.from({ length: RIPE + 1 }, (_, age) => [
      `age=${age}`,
      { model: modelAt(age) },
    ]);
    pack.blocks.set(block, { variants: Object.fromEntries(ages) });
  }
  return colors;
}

function blockOf(crop: string): string {
  return `mysticalagriculture:${crop}_crop`;
}
