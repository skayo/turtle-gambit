// Builds the sheets of block and item pictures that the GUI draws with, out of
// a Minecraft install's own files. The pictures belong to Mojang and the mods'
// authors, so the sheets stay on this computer and out of git.

import { mkdirSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { PNG } from "pngjs";
import { nameFromId } from "../../src/names.ts";
import { CHESTS, chestFront, chestTop } from "./chest.ts";
import { type Face, type Faces, facesOf, layersOf } from "./models.ts";
import { Pack } from "./pack.ts";
import {
  blank,
  decode,
  draw,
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

const pictures = pack.textures(
  new Set([
    ...[...facesByBlock.values()].flatMap(({ top, side, bottom }) =>
      [top, side, bottom].map((face) => face.texture),
    ),
    ...[...layersByItem.values()].flat(),
    ...Object.values(CHESTS).filter((id) => pack.hasTexture(id)),
  ]),
);

class Sheet {
  private readonly tiles: Picture[][] = [];
  private readonly numbers = new Map<string, number>();

  /** The number of the tile with this key, drawn the first time it's asked for. */
  add(key: string, levels: () => Picture[]): number {
    const known = this.numbers.get(key);
    if (known !== undefined) return known;
    this.numbers.set(key, this.tiles.length);
    this.tiles.push(levels());
    return this.tiles.length - 1;
  }

  get tilesAcross(): number {
    return Math.ceil(Math.sqrt(this.tiles.length));
  }

  write(name: string, level: number): void {
    const size = TILE_SIZE >> level;
    const sheet = blank(this.tilesAcross * size);
    this.tiles.forEach((levels, i) => {
      const x = (i % this.tilesAcross) * size;
      const y = Math.floor(i / this.tilesAcross) * size;
      const tile = levels[level];
      if (tile) draw(sheet, tile, x, y);
    });
    const png = new PNG(sheet);
    png.data = Buffer.from(sheet.data);
    writeFileSync(join(OUTPUT, name), PNG.sync.write(png));
  }
}

const blockSheet = new Sheet();
const white = { ...blank(TILE_SIZE), data: new Uint8Array(1024).fill(255) };
blockSheet.add("white", () => shrinking(white));

type Tiles = [top: number, side: number, bottom: number];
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

const itemSheet = new Sheet();
const items: Record<string, number> = {};
for (const [item, layers] of layersByItem) {
  items[item] = itemSheet.add(layers.join(" "), () => [
    layers.map(pictureOf).reduce(over),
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
for (let level = 0; level < 5; level++) {
  blockSheet.write(`blocks-${level}.png`, level);
}
itemSheet.write("items.png", 0);
writeFileSync(
  join(OUTPUT, "index.json"),
  JSON.stringify({
    blocks,
    blockTilesAcross: blockSheet.tilesAcross,
    items,
    itemTilesAcross: itemSheet.tilesAcross,
    ground: [...plainGround],
    ores,
    names,
  }),
);
console.log(
  `Drew ${Object.keys(blocks).length} of ${pack.blocks.size} blocks and ${Object.keys(items).length} items into ${OUTPUT}`,
);
if (unreadable > 0) console.log(`Left ${unreadable} unreadable pictures white`);

function tile(face: Face): number {
  const { texture, isTinted } = face;
  return blockSheet.add(`${texture} ${isTinted}`, () =>
    shrinking(colored(face)),
  );
}

function oreTile(face: Face): number {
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

function pictureOf(texture: string): Picture {
  const png = pictures.get(texture);
  try {
    if (png) return toTile(decode(png));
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
