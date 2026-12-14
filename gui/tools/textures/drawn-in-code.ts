import { plainBox, WHOLE_BLOCK } from "../../src/shape.ts";
import type { Model } from "./models.ts";
import type { Json, Pack } from "./pack.ts";
import { boxesOf, type Part, type Placing } from "./unfolded.ts";

// The game draws these blocks in code and not from a model file. Their shapes
// are written out here, and only the pictures come from the pack.

type Shape = Placing & { parts: readonly Part[] };

// The front of these shapes is their south side, and an icon shows the first.
const FROM_SOUTH = { north: 180, east: 270, south: 0, west: 90 };
const COLORS =
  "white light_gray gray black brown red orange yellow lime green cyan light_blue blue purple magenta pink";
const FACING_OF_SHULKER_BOX = {
  up: { x: 180 },
  down: {},
  north: { x: 270 },
  south: { x: 270, y: 180 },
  west: { x: 270, y: 270 },
  east: { x: 270, y: 90 },
};
const TURNS = {
  north: {},
  east: { y: 90 },
  south: { y: 180 },
  west: { y: 270 },
};
const FACING_OF_BARREL = {
  up: {},
  down: { x: 180 },
  north: { x: 90 },
  east: { x: 90, y: 90 },
  south: { x: 90, y: 180 },
  west: { x: 90, y: 270 },
};
const SIGN = /^(\w+):(\w+?)(_wall)?(_hanging)?_sign$/;
const BED = /^(\w+):(\w+)_bed$/;
const BANNER = /^\w+:\w+?(_wall)?_banner$/;
const HEAD = /^minecraft:(\w+?)(_wall)?_(?:head|skull)$/;
// Piglins have ears and dragons have horns, so their heads aren't a single box.
const HEADS: Record<string, readonly [shape: string, picture: string]> = {
  skeleton: ["skull", "skeleton/skeleton"],
  wither_skeleton: ["skull", "skeleton/wither_skeleton"],
  creeper: ["skull", "creeper/creeper"],
  zombie: ["head", "zombie/zombie"],
  player: ["head", "player/slim/steve"],
};
const PICTURES_OF_BANNER =
  "minecraft:entity/banner_base+minecraft:entity/banner/base";
/** A block that stands on the floor turns in this many steps. */
const ROTATIONS = 16;
const STEPS_IN_A_QUARTER = ROTATIONS / 4;

const SIGN_BOARD: Part = {
  from: [-12, -14, -1],
  size: [24, 12, 2],
  at: [0, 0],
};
const HANGING_BOARD: Part = {
  from: [-7, 0, -1],
  size: [14, 10, 2],
  at: [0, 12],
};
const CHAINS = [-5, 5].flatMap((x): Part[] => [
  {
    from: [x - 1.5, -6, 0],
    size: [3, 6, 0],
    at: [0, 6],
    turned: { around: [x, 0, 0], degrees: -45 },
  },
  {
    from: [x - 1.5, -6, 0],
    size: [3, 6, 0],
    at: [6, 6],
    turned: { around: [x, 0, 0], degrees: 45 },
  },
]);

const HEAD_OF_BED: Part[] = [
  { from: [0, 0, 7], size: [16, 16, 6], at: [0, 0] },
  { from: [0, 0, 13], size: [3, 3, 3], at: [50, 6] },
  { from: [13, 0, 13], size: [3, 3, 3], at: [50, 18] },
];
const FOOT_OF_BED: Part[] = [
  { from: [0, 0, 7], size: [16, 16, 6], at: [0, 22] },
  { from: [0, 13, 13], size: [3, 3, 3], at: [50, 0] },
  { from: [13, 13, 13], size: [3, 3, 3], at: [50, 12] },
];
const BANNER_WITHOUT_POLE: Part[] = [
  { from: [-10, -32, -2], size: [20, 40, 1], at: [0, 0], isDyed: true },
  { from: [-10, -32, -1], size: [20, 2, 2], at: [0, 42] },
];
const SKULL: Part = { from: [-4, -8, -4], size: [8, 8, 8], at: [0, 0] };

/** All but the chests are upside down, since the game turns them over. */
const SHAPES: Record<string, Shape> = {
  chest: {
    parts: [
      { from: [1, 0, 1], size: [14, 10, 14], at: [0, 19] },
      { from: [1, 9, 1], size: [14, 5, 14], at: [0, 0] },
      { from: [7, 7, 15], size: [2, 4, 1], at: [0, 0] },
    ],
  },
  left_chest: {
    parts: [
      { from: [0, 0, 1], size: [15, 10, 14], at: [0, 19] },
      { from: [0, 9, 1], size: [15, 5, 14], at: [0, 0] },
      { from: [0, 7, 15], size: [1, 4, 1], at: [0, 0] },
    ],
  },
  right_chest: {
    parts: [
      { from: [1, 0, 1], size: [15, 10, 14], at: [0, 19] },
      { from: [1, 9, 1], size: [15, 5, 14], at: [0, 0] },
      { from: [15, 7, 15], size: [1, 4, 1], at: [0, 0] },
    ],
  },
  shulker_box: {
    parts: [
      { from: [0, 0, 0], size: [16, 12, 16], at: [0, 0] },
      { from: [0, 8, 0], size: [16, 8, 16], at: [0, 28] },
    ],
  },
  sign: {
    parts: [SIGN_BOARD, { from: [-1, -2, -1], size: [2, 14, 2], at: [0, 14] }],
    origin: [8, 8, 8],
    scale: 2 / 3,
    pictureHeight: 32,
  },
  wall_sign: {
    parts: [SIGN_BOARD],
    origin: [8, 13, 15],
    scale: 2 / 3,
    pictureHeight: 32,
  },
  hanging_sign: {
    parts: [HANGING_BOARD, ...CHAINS],
    origin: [8, 6, 8],
    pictureHeight: 32,
  },
  // It hangs from a single place, such as a fence or another hanging sign.
  attached_hanging_sign: {
    parts: [
      HANGING_BOARD,
      { from: [-6, -6, 0], size: [12, 6, 0], at: [14, 6] },
    ],
    origin: [8, 6, 8],
    pictureHeight: 32,
  },
  wall_hanging_sign: {
    parts: [
      HANGING_BOARD,
      ...CHAINS,
      { from: [-8, -6, -2], size: [16, 2, 4], at: [0, 0] },
    ],
    origin: [8, 6, 8],
    pictureHeight: 32,
  },
  // Beds stand on their head end.
  bed_head: { parts: HEAD_OF_BED },
  bed_foot: { parts: FOOT_OF_BED },
  bed: {
    parts: [
      ...HEAD_OF_BED,
      ...FOOT_OF_BED.map(({ from: [x, y, z], ...rest }) => ({
        ...rest,
        from: [x, y + 16, z] as const,
      })),
    ],
  },
  banner: {
    parts: [
      ...BANNER_WITHOUT_POLE,
      { from: [-1, -30, -1], size: [2, 42, 2], at: [44, 0] },
    ],
    origin: [8, 8, 8],
    scale: 2 / 3,
  },
  wall_banner: {
    parts: BANNER_WITHOUT_POLE,
    origin: [8, 23 + 2 / 3, 15],
    scale: 2 / 3,
  },
  skull: { parts: [SKULL], origin: [8, 16, 8], pictureHeight: 32 },
  wall_skull: { parts: [SKULL], origin: [8, 12, 12], pictureHeight: 32 },
  head: { parts: [SKULL], origin: [8, 16, 8] },
  wall_head: { parts: [SKULL], origin: [8, 12, 12] },
};

const BLOCKS: Record<string, Json> = {
  "minecraft:chest": chest("normal", "normal_left", "normal_right"),
  "minecraft:trapped_chest": chest("trapped", "trapped_left", "trapped_right"),
  "minecraft:ender_chest": chest("ender"),
  // Its state doesn't say which way it faces.
  "enderstorage:ender_chest": {
    variants: { "": { model: "code:chest/enderstorage:enderchest" } },
  },
  "minecraft:shulker_box": shulkerBox("shulker"),
  ...Object.fromEntries(
    COLORS.split(" ").map((color) => [
      `minecraft:${color}_shulker_box`,
      shulkerBox(`shulker_${color}`),
    ]),
  ),
  // The mod puts the disks into this model, and turns it, in code.
  "refinedstorage:disk_drive": {
    variants: Object.fromEntries(
      Object.entries(TURNS).map(([direction, turn]) => [
        `direction=${direction}`,
        { model: "refinedstorage:block/disk_drive/base", ...turn },
      ]),
    ),
  },
  ...Object.fromEntries(
    ["", "copper_", "iron_", "gold_", "diamond_", "netherite_"].map((tier) => [
      `sophisticatedstorage:${tier}barrel`,
      sophisticatedBarrel(tier),
    ]),
  ),
};

/** The blockstate of each of these blocks, as a model file's would be. */
export function blocksDrawnInCode(pack: Pack): Map<string, Json> {
  const blocks = new Map(Object.entries(BLOCKS));
  for (const block of pack.blocks.keys()) {
    const blockstate =
      signOf(block, pack) ??
      bedOf(block, pack) ??
      bannerOf(block) ??
      headOf(block);
    if (blockstate) blocks.set(block, blockstate);
  }
  return blocks;
}

/** The models those blockstates name. */
export function modelDrawnInCode(id: string): Model | undefined {
  const [, name = "", step = "", pictures = ""] =
    id.match(/^code:([a-z_]+)(\d?)\/(.+)$/) ?? [];
  // Its state doesn't say which wood it is made of.
  if (name === "barrel") {
    return wrapped([
      "oak_barrel",
      ...(pictures === "barrel" ? [] : [pictures]),
    ]);
  }
  const shape = SHAPES[name];
  return (
    shape && {
      boxes: boxesOf(shape.parts, shape, (Number(step) * 360) / ROTATIONS),
      textures: pictures.split("+"),
    }
  );
}

function chest(single: string, left = single, right = single): Json {
  const pictureOf = (sheet: string) => `minecraft:entity/chest/${sheet}`;
  const variants = {
    ...facing("chest", pictureOf(single), {}, "type=single,"),
    ...facing("left_chest", pictureOf(left), {}, "type=left,"),
    ...facing("right_chest", pictureOf(right), {}, "type=right,"),
    // An ender chest has no type, so it needs the facing alone.
    ...facing("chest", pictureOf(single), {}),
  };
  return { variants };
}

function shulkerBox(sheet: string): Json {
  const variants = Object.entries(FACING_OF_SHULKER_BOX).map(
    ([facing, turn]) => [
      `facing=${facing}`,
      { model: `code:shulker_box/minecraft:entity/shulker/${sheet}`, ...turn },
    ],
  );
  return { variants: Object.fromEntries(variants) };
}

function sophisticatedBarrel(tier: string): Json {
  const variants = Object.entries(FACING_OF_BARREL).map(([facing, turn]) => [
    `facing=${facing}`,
    { model: `code:barrel/${tier}barrel`, ...turn },
  ]);
  return { variants: Object.fromEntries(variants) };
}

/** A sign of any mod, as long as its picture is where the game looks for it. */
function signOf(block: string, pack: Pack): Json | undefined {
  const [, mod, wood, wall, hanging] = SIGN.exec(block) ?? [];
  const picture = `${mod}:entity/signs/${hanging ? "hanging/" : ""}${wood}`;
  if (!wood || !pack.hasTexture(picture)) return undefined;
  if (wall) {
    const shape = hanging ? "wall_hanging_sign" : "wall_sign";
    return { variants: facing(shape, picture, { x: 180 }) };
  }
  if (!hanging) return { variants: rotated("sign", picture, 8) };
  return {
    variants: {
      ...rotated("hanging_sign", picture, 8, "attached=false,"),
      ...rotated("attached_hanging_sign", picture, 8, "attached=true,"),
    },
  };
}

/** A bed has two blocks, and its icon shows both. */
function bedOf(block: string, pack: Pack): Json | undefined {
  const [, mod, color] = BED.exec(block) ?? [];
  const picture = `${mod}:entity/bed/${color}`;
  if (!color || !pack.hasTexture(picture)) return undefined;
  const variants = Object.entries(TURNS).flatMap(([facing, turn]) =>
    ["head", "foot"].map((part) => [
      `facing=${facing},part=${part}`,
      { model: `code:bed_${part}/${picture}`, x: 270, ...turn },
    ]),
  );
  return {
    variants: Object.fromEntries(variants),
    icon: { model: `code:bed/${picture}`, x: 270, ...TURNS.west },
  };
}

function bannerOf(block: string): Json | undefined {
  const [isBanner, wall] = BANNER.exec(block) ?? [];
  if (!isBanner) return undefined;
  const variants = wall
    ? facing("wall_banner", PICTURES_OF_BANNER, { x: 180 })
    : rotated("banner", PICTURES_OF_BANNER, 8);
  return { variants };
}

function headOf(block: string): Json | undefined {
  const [, kind = "", wall] = HEAD.exec(block) ?? [];
  const [shape, picture] = HEADS[kind] ?? [];
  if (!shape) return undefined;
  const variants = wall
    ? facing(`wall_${shape}`, `minecraft:entity/${picture}`, { x: 180 })
    : rotated(shape, `minecraft:entity/${picture}`, 0);
  return { variants };
}

function facing(
  shape: string,
  pictures: string,
  turn: { x?: number },
  state = "",
): Json {
  return Object.fromEntries(
    Object.entries(FROM_SOUTH).map(([facing, y]) => [
      `${state}facing=${facing}`,
      { model: `code:${shape}/${pictures}`, ...turn, y },
    ]),
  );
}

/**
 * Each step that a block on the floor can be turned by, clockwise from north. A
 * blockstate turns by quarters, so the steps between are models of their own.
 */
function rotated(
  shape: string,
  pictures: string,
  rotationToNorth: number,
  state = "",
): Json {
  return Object.fromEntries(
    Array.from({ length: ROTATIONS }, (_, steps) => [
      `${state}rotation=${(rotationToNorth + steps) % ROTATIONS}`,
      {
        model: `code:${shape}${steps % STEPS_IN_A_QUARTER}/${pictures}`,
        x: 180,
        y: 180 + Math.floor(steps / STEPS_IN_A_QUARTER) * 90,
      },
    ]),
  );
}

/** Whole blocks on top of each other, such as a barrel and its metal trim. */
function wrapped(layers: readonly string[]): Model {
  const sides = ["bottom", "top", "side"];
  return {
    boxes: layers.map((_, layer) => {
      const box = plainBox(...WHOLE_BLOCK);
      box.faces = box.faces.map(([direction, , ...rest]) => {
        const side = { down: 0, up: 1 }[direction as string] ?? 2;
        return [direction, layer * sides.length + side, ...rest];
      });
      return box;
    }),
    textures: layers.flatMap((name) =>
      sides.map((side) => `sophisticatedstorage:block/${name}_${side}`),
    ),
  };
}
