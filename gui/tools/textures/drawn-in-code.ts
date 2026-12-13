import type { Box, Direction, Point } from "../../src/shape.ts";
import type { Model } from "./models.ts";
import type { Json } from "./pack.ts";

// The game draws these blocks in code and not from a model file. Their shapes
// are written out here, and only the pictures come from the pack.

type Part = { from: Point; size: Point; at: readonly [x: number, y: number] };

const SHEET_PIXELS = 64;
// The front of a chest is its south side, and an icon shows the first of these.
const CHEST_TURNS = { north: 180, east: 270, south: 0, west: 90 };
const COLORS =
  "white light_gray gray black brown red orange yellow lime green cyan light_blue blue purple magenta pink";

const SINGLE_CHEST: Part[] = [
  { from: [1, 0, 1], size: [14, 10, 14], at: [0, 19] },
  { from: [1, 9, 1], size: [14, 5, 14], at: [0, 0] },
  { from: [7, 7, 15], size: [2, 4, 1], at: [0, 0] },
];
const LEFT_HALF: Part[] = [
  { from: [0, 0, 1], size: [15, 10, 14], at: [0, 19] },
  { from: [0, 9, 1], size: [15, 5, 14], at: [0, 0] },
  { from: [0, 7, 15], size: [1, 4, 1], at: [0, 0] },
];
const RIGHT_HALF: Part[] = [
  { from: [1, 0, 1], size: [15, 10, 14], at: [0, 19] },
  { from: [1, 9, 1], size: [15, 5, 14], at: [0, 0] },
  { from: [15, 7, 15], size: [1, 4, 1], at: [0, 0] },
];
// Upside down, since the game turns it over.
const SHULKER_BOX: Part[] = [
  { from: [0, 0, 0], size: [16, 12, 16], at: [0, 0] },
  { from: [0, 8, 0], size: [16, 8, 16], at: [0, 28] },
];
const FACING_OF_SHULKER_BOX = {
  up: { x: 180 },
  down: {},
  north: { x: 270 },
  south: { x: 270, y: 180 },
  west: { x: 270, y: 270 },
  east: { x: 270, y: 90 },
};

/** The blockstate of each of these blocks, as a model file's would be. */
export const BLOCKS: Record<string, Json> = {
  "minecraft:chest": chest("normal", "normal_left", "normal_right"),
  "minecraft:trapped_chest": chest("trapped", "trapped_left", "trapped_right"),
  "minecraft:ender_chest": chest("ender"),
  "minecraft:shulker_box": shulkerBox("shulker"),
  ...Object.fromEntries(
    COLORS.split(" ").map((color) => [
      `minecraft:${color}_shulker_box`,
      shulkerBox(`shulker_${color}`),
    ]),
  ),
  "minecraft:water": { variants: { "": { model: "code:water" } } },
  "minecraft:lava": { variants: { "": { model: "code:lava" } } },
};

/** The models those blockstates name. */
export function modelDrawnInCode(id: string): Model | undefined {
  const [shape, sheet] = id.replace("code:", "").split("/");
  switch (shape) {
    case "single":
      return unfolded(SINGLE_CHEST, `chest/${sheet}`);
    case "left":
      return unfolded(LEFT_HALF, `chest/${sheet}`);
    case "right":
      return unfolded(RIGHT_HALF, `chest/${sheet}`);
    case "shulker_box":
      return unfolded(SHULKER_BOX, `shulker/${sheet}`);
    case "water":
      return fluid("water", true);
    case "lava":
      return fluid("lava", false);
  }
}

function chest(single: string, left = single, right = single): Json {
  const halves = { single, left, right };
  const variants = Object.entries(halves).flatMap(([type, sheet]) =>
    Object.entries(CHEST_TURNS).map(([facing, y]) => [
      `type=${type},facing=${facing}`,
      { model: `code:${type}/${sheet}`, y },
    ]),
  );
  // An ender chest has no type, so it needs the facing alone.
  const alone = Object.entries(CHEST_TURNS).map(([facing, y]) => [
    `facing=${facing}`,
    { model: `code:single/${single}`, y },
  ]);
  return { variants: Object.fromEntries([...variants, ...alone]) };
}

function shulkerBox(sheet: string): Json {
  const variants = Object.entries(FACING_OF_SHULKER_BOX).map(
    ([facing, turn]) => [
      `facing=${facing}`,
      { model: `code:shulker_box/${sheet}`, ...turn },
    ],
  );
  return { variants: Object.fromEntries(variants) };
}

function unfolded(parts: readonly Part[], sheet: string): Model {
  return {
    boxes: parts.map(folded),
    textures: [`minecraft:entity/${sheet}`],
  };
}

// The sheet holds each box unfolded: its top and bottom side by side, and its
// four sides in a row under them, upside down.
function folded({ from, size: [width, height, depth], at: [x, y] }: Part): Box {
  const [west, north, east] = [x, x + depth, x + depth + width];
  const [south, end] = [east + depth, east + depth + width];
  const [ends, sides, bottom] = [y, y + depth, y + depth + height];
  const pieces: Record<Direction, number[]> = {
    up: [east, sides, east + width, ends],
    down: [north, ends, east, sides],
    north: [east, bottom, north, sides],
    east: [south, bottom, east, sides],
    south: [end, bottom, south, sides],
    west: [north, bottom, west, sides],
  };
  const [x0, y0, z0] = from;
  return {
    from,
    to: [x0 + width, y0 + height, z0 + depth],
    faces: Object.entries(pieces).map(([direction, piece]) => [
      direction as Direction,
      0,
      null,
      false,
      0,
      ...piece.map((pixels) => (pixels * 16) / SHEET_PIXELS),
    ]),
  };
}

function fluid(name: string, isTinted: boolean): Model {
  const sides = ["down", "north", "east", "south", "west"] as const;
  return {
    boxes: [
      {
        from: [0, 0, 0],
        to: [16, 128 / 9, 16],
        faces: [
          ["up", 0, null, isTinted, 0],
          ...sides.map((side) => [side, 0, side, isTinted, 0] as const),
        ],
      },
    ],
    textures: [`minecraft:block/${name}_still`],
  };
}
