const PLAIN_ROCK: Record<string, string> = {
  "minecraft:deepslate": "#a5a6a8",
  "minecraft:tuff": "#b3b4ab",
  "minecraft:stone": "#bfbfbf",
};

const OTHER: Record<string, string> = {
  "minecraft:lava": "#f2761b",
  "minecraft:chest": "#a9743a",
  "minecraft:deepslate_iron_ore": "#d8a88a",
  "minecraft:deepslate_redstone_ore": "#e0261b",
  "minecraft:deepslate_gold_ore": "#f5c83a",
  "minecraft:deepslate_lapis_ore": "#2b5fd0",
  "minecraft:deepslate_diamond_ore": "#3fd6d0",
  "alltheores:deepslate_osmium_ore": "#9fc4d8",
  "alltheores:deepslate_lead_ore": "#5a5f9c",
  "alltheores:deepslate_uranium_ore": "#7fd04a",
  "minecraft:cobbled_deepslate": "#8f9094",
  "minecraft:raw_iron": "#d8a88a",
  "minecraft:redstone": "#e0261b",
  "minecraft:raw_gold": "#f5c83a",
  "minecraft:lapis_lazuli": "#2b5fd0",
  "minecraft:diamond": "#3fd6d0",
  "minecraft:coal": "#2b2b2b",
  "alltheores:raw_osmium": "#9fc4d8",
  "alltheores:raw_lead": "#5a5f9c",
  "alltheores:raw_uranium": "#7fd04a",
};

const UNKNOWN = "#b06fc4";

export function colorOf(id: string): string {
  return PLAIN_ROCK[id] ?? OTHER[id] ?? UNKNOWN;
}

export function isPlainRock(block: string): boolean {
  return block in PLAIN_ROCK;
}
