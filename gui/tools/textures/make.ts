// Builds what the GUI needs to draw blocks and items as the game does, out of a
// Minecraft install's own files. The pictures belong to Mojang and the mods'
// authors, so all of it stays on this computer and out of git.

import { mkdirSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Rules } from "../../src/block-rules.ts";
import { nameFromId } from "../../src/names.ts";
import type { PackIndex } from "../../src/pack-index.ts";
import type { Box, BoxFace, Tile } from "../../src/shape.ts";
import { rulesOf } from "./blockstates.ts";
import { BLOCKS as DRAWN_IN_CODE } from "./drawn-in-code.ts";
import { fontsOf } from "./fonts.ts";
import { guiTurnOf, layersOf, modelOf } from "./models.ts";
import { Pack, withNamespace } from "./pack.ts";
import { Sheet } from "./sheet.ts";
import {
  blank,
  decode,
  firstPicture,
  isGray,
  LEVELS,
  over,
  type Picture,
  seeThrough,
  shrinking,
  TILE_SIZE,
  toTile,
} from "./tile.ts";

const OUTPUT = join(import.meta.dirname, "../../public/textures");

/** The models of what a turtle can carry, apart from its flat items. */
const UPGRADES = {
  "minecraft:crafting_table": "computercraft:block/turtle_crafting_table",
  "computercraft:speaker": "computercraft:block/turtle_speaker",
  "computercraft:wireless_modem_normal":
    "computercraft:block/turtle_modem_normal_off",
  "computercraft:wireless_modem_advanced":
    "computercraft:block/turtle_modem_advanced_off",
  "advancedperipherals:block_reader":
    "advancedperipherals:block/turtle_block_reader",
  "advancedperipherals:chat_box": "advancedperipherals:block/turtle_chatty",
  "advancedperipherals:environment_detector":
    "advancedperipherals:block/turtle_environment",
  "advancedperipherals:geo_scanner":
    "advancedperipherals:block/turtle_geoscanner",
  "advancedperipherals:player_detector":
    "advancedperipherals:block/turtle_player",
};

/** Holds each thing once, and knows it by its number in the list. */
class Numbered<T> {
  readonly all: T[] = [];
  private readonly numbers = new Map<string, number>();

  numberOf(thing: T): number {
    const key = JSON.stringify(thing);
    const known = this.numbers.get(key);
    if (known !== undefined) return known;
    this.numbers.set(key, this.all.length);
    return this.all.push(thing) - 1;
  }
}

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
for (const [block, blockstate] of Object.entries(DRAWN_IN_CODE)) {
  pack.blocks.set(block, blockstate);
}

const rules = new Numbered<Rules>();
const models = new Numbered<string>();
const blocks: PackIndex["blocks"] = {};
for (const [block, blockstate] of pack.blocks) {
  const { rules: own, models: used } = rulesOf(blockstate);
  if (used.length === 0) continue;
  blocks[block] = [rules.numberOf(own), ...used.map((m) => models.numberOf(m))];
}

const layersByItem = new Map<string, string[]>();
const blockItems: PackIndex["blockItems"] = {};
for (const [model, { parent, ...own }] of pack.models) {
  const item = model.replace(":item/", ":");
  if (item === model || !gameNameOf(item)) continue;
  const layers = layersOf(pack, item);
  if (layers.length > 0) layersByItem.set(item, layers);
  else if (!DRAWN_IN_CODE[item]) {
    const isOnlyItsParent = parent && Object.keys(own).length === 0;
    const drawn = isOnlyItsParent ? withNamespace(parent) : model;
    blockItems[item] = [models.numberOf(drawn), guiTurnOf(pack, model)];
  }
}

const upgrades: PackIndex["upgrades"] = {};
for (const [item, model] of Object.entries(UPGRADES)) {
  if (!pack.models.has(`${model}_left`)) continue;
  upgrades[item] = {
    left: models.numberOf(`${model}_left`),
    right: models.numberOf(`${model}_right`),
  };
}

const built = models.all.map((model) => modelOf(pack, model));
const files = pack.textures(
  new Set([
    ...built.flatMap(({ textures }) => textures),
    ...[...layersByItem.values()].flat(),
  ]),
);

const white = { ...blank(TILE_SIZE), data: new Uint8Array(1024).fill(255) };
let unreadable = 0;

const blockSheet = new Sheet();
const tiles = new Numbered<Tile>();
tiles.numberOf([...blockSheet.add("white", () => shrinking(white)), 0]);

const tileNumbers = new Map<string, { tile: number; isGray: boolean }>();
for (const texture of new Set(built.flatMap((model) => model.textures))) {
  const picture = toTile(pictureOf(texture));
  const place = blockSheet.add(texture, () => shrinking(picture));
  tileNumbers.set(texture, {
    tile: tiles.numberOf([...place, seeThrough(picture)]),
    isGray: isGray(picture),
  });
}

const shapes = new Numbered<Box[]>();
const shapedModels = built.map(({ boxes, textures }) => {
  const used = textures.map((texture) => tileNumbers.get(texture));
  // A picture that has its own colors isn't meant to be colored in.
  const asMeant = (face: BoxFace): BoxFace =>
    face[3] && !used[face[1]]?.isGray ? (face.with(3, false) as never) : face;
  const shape = shapes.numberOf(
    boxes.map((box) => ({ ...box, faces: box.faces.map(asMeant) })),
  );
  return [shape, ...used.map((picture) => picture?.tile ?? 0)] as const;
});

const itemSheet = new Sheet();
const items: PackIndex["items"] = {};
for (const [item, layers] of layersByItem) {
  const place = itemSheet.add(layers.join(" "), () => [
    layers.map((layer) => toTile(pictureOf(layer), TILE_SIZE)).reduce(over),
  ]);
  items[item] = [...place, 0];
}

const names: Record<string, string> = {};
for (const id of new Set([
  ...Object.keys(blocks),
  ...Object.keys(items),
  ...Object.keys(blockItems),
])) {
  const name = gameNameOf(id);
  if (name && name !== nameFromId(id)) names[id] = name;
}

const index: PackIndex = {
  names,
  items,
  blockItems,
  upgrades,
  blocks,
  rules: rules.all,
  models: shapedModels,
  shapes: shapes.all,
  tiles: tiles.all,
};
mkdirSync(OUTPUT, { recursive: true });
for (const level of LEVELS) {
  writeFileSync(join(OUTPUT, `blocks-${level}.png`), blockSheet.png(level));
}
writeFileSync(join(OUTPUT, "items.png"), itemSheet.png(0));
writeFileSync(join(OUTPUT, "index.json"), JSON.stringify(index));
for (const [file, font] of fontsOf(pack)) {
  writeFileSync(join(OUTPUT, file), font);
}

const drawn = Object.values(blocks).filter(([, first]) => {
  const [shape] = shapedModels[first ?? -1] ?? [];
  return shape !== undefined && (shapes.all[shape]?.length ?? 0) > 0;
});
console.log(
  `Drew ${drawn.length} of ${pack.blocks.size} blocks and ${Object.keys(items).length} items into ${OUTPUT}`,
);
if (unreadable > 0) console.log(`Left ${unreadable} unreadable pictures white`);

function pictureOf(texture: string): Picture {
  const file = files.get(texture);
  try {
    if (file) return firstPicture(decode(file), pack.textureNotes.get(texture));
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
