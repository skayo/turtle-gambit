import type { Position } from "../world.ts";

const VEIN_SPACING = 7;
const TUFF_SPACING = 13;

const ORES = [
  "minecraft:deepslate_iron_ore",
  "minecraft:deepslate_iron_ore",
  "minecraft:deepslate_redstone_ore",
  "minecraft:deepslate_gold_ore",
  "minecraft:deepslate_lapis_ore",
  "minecraft:deepslate_diamond_ore",
  "alltheores:deepslate_osmium_ore",
  "alltheores:deepslate_lead_ore",
  "alltheores:deepslate_uranium_ore",
];

/** Made up deep rock with ore veins and one cave, the same on every run. */
export function rockAt(position: Position): string | null {
  if (inCave(position)) return position.y <= -56 ? "minecraft:lava" : null;
  return oreAt(position) ?? plainRockAt(position);
}

function oreAt(position: Position): string | undefined {
  const { cell, distance } = nearestCenter(position, VEIN_SPACING, 2);
  if (random(cell, 1) > 0.7) return undefined;
  if (distance > 0.9 + random(cell, 2) * 1.1) return undefined;
  return ORES[Math.floor(random(cell, 3) * ORES.length)];
}

function plainRockAt(position: Position): string {
  const { cell, distance } = nearestCenter(position, TUFF_SPACING, 4);
  const radius = 2 + random(cell, 4) * 4;
  return distance < radius ? "minecraft:tuff" : "minecraft:deepslate";
}

function inCave({ x, y, z }: Position): boolean {
  if (x < 1206 || x > 1246) return false;
  const centerY = -52 + 1.5 * Math.sin(x / 6);
  const centerZ = -893 + 7 * Math.sin(x / 11);
  const radius = 3.4 + 0.9 * Math.sin(x / 4);
  return Math.hypot(y - centerY, z - centerZ) < radius;
}

function nearestCenter(position: Position, spacing: number, wander: number) {
  const cell = {
    x: Math.floor(position.x / spacing),
    y: Math.floor(position.y / spacing),
    z: Math.floor(position.z / spacing),
  };
  const offset = (salt: number) =>
    spacing / 2 + (random(cell, salt) - 0.5) * wander;
  const distance = Math.hypot(
    position.x - (cell.x * spacing + offset(5)),
    position.y - (cell.y * spacing + offset(6)),
    position.z - (cell.z * spacing + offset(7)),
  );
  return { cell, distance };
}

function random({ x, y, z }: Position, salt: number): number {
  let hash =
    Math.imul(x, 374761393) ^
    Math.imul(y, 668265263) ^
    Math.imul(z, 1440662683) ^
    Math.imul(salt, 1274126177);
  hash = Math.imul(hash ^ (hash >>> 13), 1103515245);
  hash = Math.imul(hash ^ (hash >>> 16), 2246822519);
  return ((hash ^ (hash >>> 13)) >>> 0) / 2 ** 32;
}
