// Builds the sheets of block and item pictures that the GUI draws with, out of
// a Minecraft install's own files. The pictures belong to Mojang and the mods'
// authors, so the sheets stay on this computer and out of git.

import { mkdirSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { nameFromId } from "../../src/names.ts";
import type { Quad, Tile } from "../../src/shape.ts";
import { CHESTS, chestFront, chestTop } from "./chest.ts";
import { type Face, type Faces, facesOf, layersOf, quadsOf } from "./models.ts";
import { Pack } from "./pack.ts";
import { Sheet } from "./sheet.ts";
import {
  blank,
  decode,
  LEVELS,
  opaque,
  over,
  type Picture,
  shrinking,
  shrinkingOre,
  TILE_SIZE,
  tinted,
  toTile,
} from "./tile.ts";

const OUTPUT = join(import.meta.dirname, "../../public/textures");
const WATER = [63, 118, 228] as const;

// What caves are carved through, with ore and water taken back out.
const GROUND = [
  "minecraft:overworld_carver_replaceables",
  "minecraft:nether_carver_replaceables",
];
const ALSO_GROUND = ["bedrock", "cobblestone", "cobbled_deepslate", "clay"];

const paths = process.argv.slice(2);
if (paths.length === 0) {
  console.error("Usage: npm run textures -- CLIENT_JAR MODS_FOLDER");
  process.exit(1);
}
const jars = paths.flatMap((path) =>
  statSync(path).isDirectory()
    ? readdirSync(path)
        .filter((file) => file.endsWith(".jar"))
        .map((file) => join(path, file))
    : [path],
);
console.log(`Reading ${jars.length} jars`);
const pack = new Pack(jars);

const taggedOre = pack.blocksTagged("c:ores");
const isOre = (id: string) => taggedOre.has(id) || /_ores?$/.test(id);

const facesByBlock = new Map<string, Faces>();
for (const block of pack.blocks.keys()) {
  const faces = facesOf(pack, block);
  if (faces) facesByBlock.set(block, faces);
}
const layersByItem = new Map<string, string[]>();
for (const model of pack.models.keys()) {
  const item = model.replace(":item/", ":");
  if (item === model || !gameNameOf(item)) continue;
  const layers = layersOf(pack, item);
  if (layers.length > 0) layersByItem.set(item, layers);
}

const turtles = ["normal", "advanced"].map((kind) => ({
  block: `computercraft:turtle_${kind}`,
  quads: quadsOf(pack, `computercraft:block/turtle_${kind}`),
}));

const pictures = pack.textures(
  new Set([
    ...turtles.flatMap(({ quads }) => quads.map(({ texture }) => texture)),
    ...[...facesByBlock.values()].flatMap(({ top, side, bottom }) =>
      [top, side, bottom].map((face) => face.texture),
    ),
    ...[...layersByItem.values()].flat(),
    ...Object.values(CHESTS).filter((id) => pack.hasTexture(id)),
  ]),
);

const blockSheet = new Sheet();
const white = { ...blank(TILE_SIZE), data: new Uint8Array(1024).fill(255) };
blockSheet.add("white", () => shrinking(white));

type Tiles = [top: Tile, side: Tile, bottom: Tile];
const blocks: Record<string, Tiles> = {};
const ores: Record<string, Tiles> = {};
let unreadable = 0;
for (const [block, { top, side, bottom }] of facesByBlock) {
  blocks[block] = [tile(top), tile(side), tile(bottom)];
  if (isOre(block))
    ores[block] = [oreTile(top), oreTile(side), oreTile(bottom)];
}
for (const [chest, texture] of Object.entries(CHESTS)) {
  const png = pictures.get(texture);
  if (!png) continue;
  const sheet = decode(png);
  const add = (side: string, picture: Picture) =>
    blockSheet.add(`${chest} ${side}`, () => shrinking(opaque(picture)));
  const top = add("top", chestTop(sheet));
  blocks[chest] = [top, add("front", chestFront(sheet)), top];
}

const turtleShapes: Record<string, Quad[]> = {};
for (const { block, quads } of turtles) {
  turtleShapes[block] = quads.map(({ texture, isTinted, ...quad }) => ({
    ...quad,
    tile: tile({ texture, isTinted }),
  }));
}

const itemSheet = new Sheet();
const items: Record<string, Tile> = {};
for (const [item, layers] of layersByItem) {
  items[item] = itemSheet.add(layers.join(" "), () => [
    layers.map((layer) => pictureOf(layer, TILE_SIZE)).reduce(over),
  ]);
}

const ground = GROUND.flatMap((tag) => [...pack.blocksTagged(tag)]);
const plainGround = new Set([
  ...ground.filter((id) => !isOre(id) && !/water|lava|:raw_/.test(id)),
  ...ALSO_GROUND.map((name) => `minecraft:${name}`),
]);

const names: Record<string, string> = {};
for (const id of new Set([...Object.keys(blocks), ...Object.keys(items)])) {
  const name = gameNameOf(id);
  if (name && name !== nameFromId(id)) names[id] = name;
}

mkdirSync(OUTPUT, { recursive: true });
for (const level of LEVELS) {
  writeFileSync(join(OUTPUT, `blocks-${level}.png`), blockSheet.png(level));
}
writeFileSync(join(OUTPUT, "items.png"), itemSheet.png(0));
writeFileSync(
  join(OUTPUT, "index.json"),
  JSON.stringify({
    blocks,
    ores,
    turtles: turtleShapes,
    items,
    ground: [...plainGround],
    names,
  }),
);
console.log(
  `Drew ${Object.keys(blocks).length} of ${pack.blocks.size} blocks and ${Object.keys(items).length} items into ${OUTPUT}`,
);
if (unreadable > 0) console.log(`Left ${unreadable} unreadable pictures white`);

function tile(face: Face): Tile {
  const { texture, isTinted } = face;
  return blockSheet.add(`${texture} ${isTinted}`, () =>
    shrinking(colored(face)),
  );
}

function oreTile(face: Face): Tile {
  return blockSheet.add(`${face.texture} ore`, () =>
    shrinkingOre(colored(face)),
  );
}

function colored({ texture, isTinted }: Face): Picture {
  const picture = pictureOf(texture);
  const isWater = texture.startsWith("minecraft:block/water_");
  if (isWater) return opaque(tinted(picture, WATER));
  return opaque(isTinted ? tinted(picture) : picture);
}

function pictureOf(texture: string, widest?: number): Picture {
  const png = pictures.get(texture);
  try {
    if (png) return toTile(decode(png), widest);
  } catch {
    // The game can't draw a broken picture either.
  }
  unreadable++;
  return white;
}

function gameNameOf(id: string): string | undefined {
  const key = id.replace(":", ".").replaceAll("/", ".");
  return pack.names[`block.${key}`] ?? pack.names[`item.${key}`];
}
