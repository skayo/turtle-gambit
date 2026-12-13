/** "minecraft:deepslate_iron_ore" is "Deepslate Iron Ore". */
export function nameFromId(id: string): string {
  return id
    .slice(id.indexOf(":") + 1)
    .split(/[_/]/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

const PLAIN = new Set([
  "minecraft:stone",
  "minecraft:deepslate",
  "minecraft:tuff",
  "minecraft:granite",
  "minecraft:diorite",
  "minecraft:andesite",
  "minecraft:calcite",
  "minecraft:dirt",
  "minecraft:gravel",
  "minecraft:sand",
  "minecraft:cobblestone",
  "minecraft:cobbled_deepslate",
  "minecraft:bedrock",
  "minecraft:netherrack",
  "minecraft:end_stone",
]);

/** Whether a block is so common underground that it says little. */
export function isPlain(id: string): boolean {
  return PLAIN.has(id);
}
