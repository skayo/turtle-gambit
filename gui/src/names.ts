/** "minecraft:deepslate_iron_ore" is "Deepslate Iron Ore". */
export function nameFromId(id: string): string {
  return id
    .slice(id.indexOf(":") + 1)
    .split(/[_/]/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}
