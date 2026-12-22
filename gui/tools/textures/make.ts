// Builds what the GUI needs to draw blocks and items as the game does, out of a
// Minecraft install's own files. The pictures belong to Mojang and the mods'
// authors, so all of it stays on this computer and out of git.

import {
  existsSync,
  mkdirSync,
  readdirSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { join } from "node:path";
import type { Rules } from "../../src/block-rules.ts";
import { nameFromId } from "../../src/names.ts";
import type {
  Animation,
  LiquidPictures,
  ModelPicture,
  PackIndex,
} from "../../src/pack-index.ts";
import type { Joins } from "../../src/seamless.ts";
import type { Box, BoxFace, Patch, Tile } from "../../src/shape.ts";
import { tintOf } from "../../src/tints.ts";
import { joinAthena } from "./athena.ts";
import { rulesOf } from "./blockstates.ts";
import { cloud } from "./cloud.ts";
import { joinCreate } from "./create.ts";
import { addCrops } from "./crops.ts";
import { blocksDrawnInCode, LARGE_PICTURES } from "./drawn-in-code.ts";
import { fontsOf } from "./fonts.ts";
import { stackPanes } from "./fusion.ts";
import { invisibleIn } from "./invisible.ts";
import { hasArms, joinCables, joinPipes, networkOf } from "./joining.ts";
import { drawMachines } from "./machines.ts";
import { guiTurnOf, layersOf, liquidOf, modelOf } from "./models.ts";
import { Pack, withNamespace } from "./pack.ts";
import { drawPipes } from "./pipes.ts";
import { potsOf } from "./pots.ts";
import { fileOf } from "./seamless.ts";
import { Sheet } from "./sheet.ts";
import { skyOf } from "./sky.ts";
import {
  blank,
  coloredIn,
  decode,
  type Frame,
  framesOf,
  isGray,
  LEVELS,
  over,
  type Picture,
  seeThrough,
  shrinking,
  squareOf,
  TILE_SIZE,
  toTile,
} from "./tile.ts";
import { drawXnet } from "./xnet.ts";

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
// A pack changes the mods, and adds to them, from folders beside theirs.
const beside = paths
  .filter((path) => statSync(path).isDirectory())
  .map((path) => join(path, ".."));
const changes = beside
  .map((folder) => join(folder, "kubejs"))
  .filter((folder) => existsSync(folder));
const pack = new Pack([...jars, ...changes]);
const tints = Object.assign(
  {},
  ...beside.map((folder) =>
    addCrops(pack, join(folder, "config/mysticalcustomization/crops")),
  ),
);
pack.drawnInCode.set("xycraft_core:block/cloudfx", cloud());
const drawnInCode = blocksDrawnInCode(pack);
for (const [block, blockstate] of drawnInCode) {
  pack.blocks.set(block, blockstate);
}
joinCables(pack);
joinPipes(pack);
drawPipes(pack);
drawXnet(pack);
drawMachines(pack);
joinAthena(pack);
joinCreate(pack);
stackPanes(pack);

const rules = new Numbered<Rules>();
const models = new Numbered<string>();
const blocks: PackIndex["blocks"] = {};
const joining: PackIndex["joining"] = {};
const liquidBlocks = new Map<string, { still: string; flowing: string }>();
for (const [block, blockstate] of pack.blocks) {
  const { rules: own, models: used } = rulesOf(blockstate);
  const [first, ...others] = used;
  if (!first) continue;
  const liquid = others.length === 0 && liquidOf(pack, first);
  if (liquid) liquidBlocks.set(block, liquid);
  else {
    const numbers = used.map((model) => models.numberOf(model));
    blocks[block] = [rules.numberOf(own), ...numbers];
  }
  const network = networkOf(block);
  if (network) {
    joining[block] = {
      network,
      ...(hasArms(blockstate) && { hasArms: true }),
    };
  }
}

const layersByItem = new Map<string, string[]>();
const blockItems: PackIndex["blockItems"] = {};
for (const [model, { parent, ...own }] of pack.models) {
  const item = model.replace(":item/", ":");
  if (item === model || !gameNameOf(item)) continue;
  const layers = layersOf(pack, item);
  const icon = drawnInCode.get(item)?.icon;
  if (layers.length > 0) layersByItem.set(item, layers);
  else if (icon) {
    const { x = 0, y = 0 } = icon;
    blockItems[item] = [models.numberOf(icon.model), y / 90, x / 90];
  } else if (!drawnInCode.has(item)) {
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
const blockTextures = new Set([
  ...built.flatMap(({ textures }) =>
    textures.flatMap((texture) =>
      typeof texture === "string"
        ? texture
        : [texture.alone, ...texture.pictures],
    ),
  ),
  ...[...liquidBlocks.values()].flatMap(Object.values<string>),
]);
const files = pack.textures(
  new Set(
    [...blockTextures, ...[...layersByItem.values()].flat()].map(
      (texture) => fileOf(texture).texture,
    ),
  ),
);
const decodedFiles = new Map<string, Picture>();

const white = { ...blank(TILE_SIZE), data: new Uint8Array(1024).fill(255) };
let unreadable = 0;

const blockSheet = new Sheet();
const tiles = new Numbered<Tile>();
tiles.numberOf([...blockSheet.add("white", () => shrinking(white)), 0]);

const animations: Animation[] = [];
const tileNumbers = new Map<string, { tile: number; isGray: boolean }>();
for (const texture of blockTextures) {
  const frames = framesIn(texture).map(({ picture, number, ticks }) => {
    const tile = toTile(picture, LARGE_PICTURES[texture]);
    const spot = blockSheet.add(`${texture} ${number}`, () => shrinking(tile));
    return { tile, spot, ticks };
  });
  const [column = 0, row = 0, width = 1] = frames[0]?.spot ?? [];
  const showsThrough = Math.max(...frames.map(({ tile }) => seeThrough(tile)));
  const still = [column, row, width, showsThrough] as const;
  const moves = frames.length > 1;
  tileNumbers.set(texture, {
    tile: tiles.numberOf(moves ? [...still, animations.length] : still),
    isGray: frames.every(({ tile }) => isGray(tile)),
  });
  if (moves) {
    const { interpolate } = pack.textureNotes.get(texture).animation;
    animations.push({
      frames: frames.map(({ spot, ticks }) => [spot[0], spot[1], ticks]),
      ...(interpolate && { fades: true }),
    });
  }
}

const tileOf = (texture: string) => tileNumbers.get(texture)?.tile ?? 0;
const seamless = new Numbered<number[]>();
const joins = new Numbered<Joins>();
const shapes = new Numbered<(Box | Patch)[]>();
const shapedModels = built.map(({ boxes, patches = [], textures }) => {
  // A picture that has its own colors isn't meant to take the block's.
  const tintAsMeant = (tint: boolean | number, tile: number) => {
    const texture = textures[tile] ?? "";
    const alone = typeof texture === "string" ? texture : texture.alone;
    return tint === true ? (tileNumbers.get(alone)?.isGray ?? false) : tint;
  };
  const asMeant = (face: BoxFace): BoxFace =>
    face.with(3, tintAsMeant(face[3], face[1])) as never;
  const shape = shapes.numberOf([
    ...boxes.map((box) => ({ ...box, faces: box.faces.map(asMeant) })),
    ...patches.map((patch) => ({
      ...patch,
      tint: tintAsMeant(patch.tint, patch.tile),
    })),
  ]);
  const pictures = textures.map((texture): ModelPicture => {
    if (typeof texture === "string") return tileOf(texture);
    return [
      tileOf(texture.alone),
      seamless.numberOf(texture.pictures.map(tileOf)),
      joins.numberOf(texture.joins),
    ];
  });
  return [shape, ...pictures] as const;
});

const liquids: Record<string, LiquidPictures> = {};
for (const [block, { still, flowing }] of liquidBlocks) {
  liquids[block] = {
    still: tileOf(still),
    flowing: tileOf(flowing),
    isTinted: tileNumbers.get(still)?.isGray ?? false,
  };
}

const itemSheet = new Sheet();
const items: PackIndex["items"] = {};
for (const [item, layers] of layersByItem) {
  // A block that takes a color, such as grass, has a gray icon as well.
  const isBlock = pack.blocks.has(item);
  const color = isBlock ? tintOf({ name: item, state: {} }) : undefined;
  const place = itemSheet.add([...layers, ...(color ?? [])].join(" "), () => {
    const icon = layers
      .map((layer) => toTile(framesIn(layer)[0].picture, TILE_SIZE))
      .reduce(over);
    return [color && isGray(icon) ? coloredIn(icon, color) : icon];
  });
  items[item] = [...place, 0];
}

const names: Record<string, string> = {};
for (const id of new Set([
  ...Object.keys(blocks),
  ...Object.keys(liquids),
  ...Object.keys(items),
  ...Object.keys(blockItems),
])) {
  const name = gameNameOf(id);
  if (name && name !== nameFromId(id)) names[id] = name;
}

const pots = potsOf(pack);
const sky = skyOf(pack, blockSheet);
const index: PackIndex = {
  names,
  items,
  blockItems,
  upgrades,
  blocks,
  joining,
  invisible: invisibleIn(pack),
  pots,
  tints,
  rules: rules.all,
  models: shapedModels,
  seamless: seamless.all,
  joins: joins.all,
  shapes: shapes.all,
  tiles: tiles.all,
  animations,
  liquids,
  ...(sky && { sky }),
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

const shaped = Object.values(blocks).filter(([, first]) => {
  const [shape] = shapedModels[first ?? -1] ?? [];
  return shape !== undefined && (shapes.all[shape]?.length ?? 0) > 0;
});
console.log(
  `Drew ${shaped.length + liquidBlocks.size} of ${pack.blocks.size} blocks and ${Object.keys(items).length} items into ${OUTPUT}`,
);
console.log(
  `Potted ${Object.keys(pots.soils).length} soils and ${Object.keys(pots.plants).length} seeds`,
);
if (unreadable > 0) console.log(`Left ${unreadable} unreadable pictures white`);

function framesIn(texture: string): readonly [Frame, ...Frame[]] {
  const drawn = pack.drawnInCode.get(texture);
  if (drawn) return [{ picture: drawn, number: 0, ticks: 1 }];
  const { texture: name, piece } = fileOf(texture);
  const file = files.get(name);
  try {
    if (file && piece) {
      const whole = decodedFiles.get(name) ?? decode(file);
      decodedFiles.set(name, whole);
      const picture = squareOf(whole, piece.x, piece.y, piece.across);
      return [{ picture, number: 0, ticks: 1 }];
    }
    if (file) return framesOf(decode(file), pack.textureNotes.get(texture));
  } catch {
    // The game can't draw a broken picture either.
  }
  unreadable++;
  return [{ picture: white, number: 0, ticks: 1 }];
}

function gameNameOf(id: string): string | undefined {
  const key = id.replace(":", ".").replaceAll("/", ".");
  return pack.names[`block.${key}`] ?? pack.names[`item.${key}`];
}
