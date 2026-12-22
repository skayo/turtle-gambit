import { DIRECTIONS, WHOLE_BLOCK } from "../../src/shape.ts";
import { rulesOf } from "./blockstates.ts";
import type { Json, Pack } from "./pack.ts";
import type { Seamless } from "./seamless.ts";
import { blank, TILE_SIZE } from "./tile.ts";

// A mod's own loader makes these models in code. Each is written out here as one
// that the game could read, out of the pictures and the models that it names.

type Draw = (model: Json, pack: Pack) => Json;

const TURNS = {
  north: {},
  east: { y: 90 },
  south: { y: 180 },
  west: { y: 270 },
};
/** Refined Storage's blocks can also face up or down, and turn while they do. */
const TURNS_OF_STORAGE = {
  ...TURNS,
  up_north: { x: 270, y: 180 },
  up_east: { x: 270, y: 270 },
  up_south: { x: 270 },
  up_west: { x: 270, y: 90 },
  down_north: { x: 90 },
  down_east: { x: 90, y: 270 },
  down_south: { x: 90, y: 180 },
  down_west: { x: 90, y: 90 },
};
const STORAGE =
  /^(refinedstorage|cabletiers):(\w+_)?(disk_interface|disk_drive|portable_grid)$/;

/** How each of Immersive Engineering's blocks names the pictures of its sides. */
const NAMES_OF_SIDES: Record<string, Json> = {
  side_top_bottom: { up: "up_none", down: "down_none", side: "side_none" },
  side_vertical: { up: "up_none", down: "up_none", side: "side_none" },
  vertical: { up: "up_none", down: "up_none", side: "side" },
  all_same_texture: { up: "side_none", down: "side_none", side: "side_none" },
};
const CONVEYORS: Record<string, readonly [picture: string, wall: string]> = {
  basic: ["conveyor", "casing_walls"],
  dropper: ["dropper", "casing_walls"],
  extract: ["conveyor", "casing_walls"],
  redstone: ["conveyor", "casing_walls"],
  splitter: ["split", "split_wall"],
  vertical: ["vertical", "casing_walls"],
};

/** A backpack's parts, and the state that has each. */
const BACKPACK = "sophisticatedbackpacks:block/backpack";
const PARTS_OF_BACKPACK: readonly (readonly [part: string, when?: Json])[] = [
  ["base"],
  ["straps"],
  ["left_pouch", { left_tank: false }],
  ["left_tank", { left_tank: true }],
  ["right_pouch", { right_tank: false }],
  ["right_tank", { right_tank: true }],
  ["front_pouch", { battery: false }],
  ["battery", { battery: true }],
];
/** Its cloth and its trim, which nobody has dyed. */
const COLORS_OF_BACKPACK = ["FFCC613A", "FF622E1A"];

const QUARTZ_GLASS = "ae2:block/glass/quartz_glass";
/** Its picture's name has a 1 for each side without glass, from left to top. */
const FRAME: Seamless = {
  alone: `${QUARTZ_GLASS}_frame1111`,
  pictures: [...Array(16).keys()].map((way) => {
    const open = (15 - way).toString(2).padStart(4, "0");
    return `${QUARTZ_GLASS}_frame${open}`;
  }),
  joins: {
    any: [{ block: "ae2:quartz_glass" }, { block: "ae2:quartz_vibrant_glass" }],
  },
};

const LOADERS: Record<string, Draw> = {
  "modern_industrialization:machine": machine,
  "modern_industrialization:use_block_model": ({ block }, pack) => ({
    parent: firstModelOf(pack, block),
  }),
  // The disks in it are only in the block's own data, and so is its power.
  "refinedstorage:disk_drive": () => ({
    parent: "refinedstorage:block/disk_drive/base",
  }),
  "refinedstorage:portable_grid": () => ({
    parent: "refinedstorage:block/portable_grid/inactive",
  }),
  "refinedstorage:disk_interface": ({ color }) => ({
    parent: `refinedstorage:block/disk_interface/base_${color}`,
  }),
  ...Object.fromEntries(
    ["elite", "ultra", "mega", "creative"].map((tier): [string, Draw] => [
      `cabletiers:${tier}_disk_interface`,
      ({ color }) => ({
        parent: `cabletiers:block/${tier}_disk_interface/base_${color}`,
      }),
    ]),
  ),
  "mekanism:energy_cube": ({ loader, frame, ...model }) => ({
    ...model,
    elements: [
      ...frame,
      ...Object.entries<Json>(model)
        .filter(([part]) => /(LEDs|Port)$/.test(part))
        .flatMap(([, elements]) => elements),
    ],
  }),
  "immersiveengineering:conf_sides": ({ type, base_name }) => {
    const names = NAMES_OF_SIDES[type] ?? {};
    return cube((side) => `${base_name}_${names[side] ?? names.side}`);
  },
  "immersiveengineering:models/conveyor": conveyor,
  "sophisticatedbackpacks:backpack": (model, pack) =>
    whole(
      PARTS_OF_BACKPACK.filter(([, when]) =>
        Object.values(when ?? {}).every((isSo) => !isSo),
      ).map(([part]) => partOfBackpack(pack, model.textures.clips, part)),
    ),
  "enderio:painted_block": ({ reference }, pack) => ({
    parent: firstModelOf(pack, reference),
  }),
  "extendedae:ex_drive": () => ({
    parent: "extendedae:block/extended_drive/extended_me_drive_base",
  }),
};

/** Writes out the models that mods make in code, and turns their blocks. */
export function drawMachines(pack: Pack): void {
  drawAppliedEnergistics(pack);
  for (const [block, blockstate] of pack.blocks) {
    const [model = ""] = rulesOf(blockstate).models;
    const { loader, reference, clips } = settingsOf(pack, model);
    if (STORAGE.test(block)) {
      pack.blocks.set(block, turnedBy("direction", TURNS_OF_STORAGE, model));
    } else if (loader === "immersiveengineering:models/conveyor") {
      pack.blocks.set(block, turnedBy("facing", TURNS, model));
    } else if (loader === "enderio:painted_block") {
      pack.blocks.set(block, pack.blocks.get(reference));
    } else if (loader === "sophisticatedbackpacks:backpack") {
      pack.blocks.set(block, backpack(pack, clips));
    }
  }
  for (const [id, model] of pack.models) {
    const draw = LOADERS[model.loader];
    const { display } = model;
    if (draw) pack.models.set(id, { ...draw(model, pack), display });
  }
}

/** One of Modern Industrialization's, off, with its front to the north. */
function machine({ casing, default_overlays: overlays }: Json): Json {
  const names: Record<string, readonly string[]> = {
    up: ["top_s", "top"],
    down: ["bottom_s", "bottom"],
    north: ["front", "side"],
    east: ["left", "side"],
    south: ["back", "side"],
    west: ["right", "side"],
  };
  const pictureOn = (side: string) =>
    names[side]?.map((name) => overlays[name]).find(Boolean);
  const id = casing.includes(":")
    ? casing
    : `modern_industrialization:${casing}`;
  return whole([
    { parent: id.replace(":", ":machine_casing/") },
    cube(pictureOn),
  ]);
}

/** One that carries things north. */
function conveyor({ conveyorType }: Json): Json {
  const kind = conveyorType.split(":")[1];
  const [picture, wall] = CONVEYORS[kind] ?? [];
  const parts =
    kind === "vertical" ? ["_vertical"] : ["", "_wall_left", "_wall_right"];
  const folder = "immersiveengineering:block/";
  return whole(
    parts.map((part) => ({
      parent: `${folder}metal_device/ie_conveyor${part}`,
      textures: {
        conveyor: `${folder}conveyor/${picture}`,
        wall: `${folder}conveyor/${wall}`,
      },
    })),
  );
}

function backpack(pack: Pack, clips: string): Json {
  const parts = Object.entries(TURNS).flatMap(([facing, turn]) =>
    PARTS_OF_BACKPACK.map(([part, when]) => {
      const model = `${BACKPACK}_${part}/${clips.replace(":", "/")}`;
      pack.models.set(model, partOfBackpack(pack, clips, part));
      return { when: { facing, ...when }, apply: { model, ...turn } };
    }),
  );
  return { multipart: parts };
}

function partOfBackpack(pack: Pack, clips: string, part: string): Json {
  const { textures, elements, ...model } =
    pack.models.get(`${BACKPACK}_${part}`) ?? {};
  const colored = (face: Json) => {
    const color = COLORS_OF_BACKPACK[face.tintindex];
    return color ? { ...face, neoforge_data: { color } } : face;
  };
  return {
    ...model,
    textures: { ...textures, clips },
    elements: elements?.map((element: Json) => ({
      ...element,
      faces: Object.fromEntries(
        Object.entries(element.faces).map(([side, face]) => [
          side,
          colored(face),
        ]),
      ),
    })),
  };
}

/** Its models that only its code draws are empty, and so are those of its addons. */
function drawAppliedEnergistics(pack: Pack): void {
  const isEmpty = (id: string) =>
    Object.keys(pack.models.get(id) ?? { a: 0 }).length === 0;
  // What a finished computer shows depends on all of it, so these stay blocks.
  for (const id of pack.models.keys()) {
    const alone = id.replace(/_formed$/, "");
    if (alone !== id && isEmpty(id) && pack.models.has(alone)) {
      pack.models.set(id, { parent: alone });
    }
  }
  // The mod has no picture for glass that goes on past all four sides.
  pack.drawnInCode.set(`${QUARTZ_GLASS}_frame0000`, blank(TILE_SIZE));
  pack.models.set("ae2:block/drive", { parent: "ae2:block/drive/drive_base" });
  pack.models.set(
    "ae2:block/quartz_glass",
    whole([
      cube(() => `${QUARTZ_GLASS}_a`),
      cube(() => FRAME.alone, { seamless: FRAME }),
    ]),
  );
}

function settingsOf(pack: Pack, model: string): Json {
  const own = pack.models.get(model) ?? {};
  const { loader, textures } = own.loader
    ? own
    : (pack.models.get(own.parent) ?? {});
  return { ...own, loader, clips: { ...textures, ...own.textures }.clips };
}

/** One that turns with a property of its state. */
function turnedBy(
  property: string,
  turns: Record<string, Json>,
  model: string,
): Json {
  const variants = Object.entries(turns).map(([value, turn]) => [
    `${property}=${value}`,
    { model, ...turn },
  ]);
  return { variants: Object.fromEntries(variants) };
}

function firstModelOf(pack: Pack, block: string): string | undefined {
  return rulesOf(pack.blocks.get(block)).models[0];
}

/** All of these models as one. */
function whole(parts: readonly Json[]): Json {
  return {
    loader: "neoforge:composite",
    children: Object.fromEntries(parts.entries()),
  };
}

/** A whole block, on the sides that have a picture. */
function cube(
  pictureOn: (side: string) => string | undefined,
  face: Json = {},
): Json {
  const faces = DIRECTIONS.flatMap((side) => {
    const texture = pictureOn(side);
    return texture ? [[side, { texture, cullface: side, ...face }]] : [];
  });
  const [from, to] = WHOLE_BLOCK;
  return { elements: [{ from, to, faces: Object.fromEntries(faces) }] };
}
