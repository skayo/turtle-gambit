import { blank, type Picture, put, toTile } from "./tile.ts";

/** Chests whose picture is one sheet folded around them, upside down. */
export const CHESTS: Record<string, string> = {
  "minecraft:chest": "minecraft:entity/chest/normal",
  "minecraft:trapped_chest": "minecraft:entity/chest/trapped",
  "minecraft:ender_chest": "minecraft:entity/chest/ender",
};

export function chestTop(sheet: Picture): Picture {
  const top = blank(14);
  copy(sheet, { x: 28, y: 0, width: 14, height: 14 }, top, 0);
  return toTile(top);
}

export function chestFront(sheet: Picture): Picture {
  const front = blank(14);
  copy(sheet, { x: 42, y: 33, width: 14, height: 9 }, front, 5);
  copy(sheet, { x: 42, y: 14, width: 14, height: 5 }, front, 0);
  copy(sheet, { x: 1, y: 1, width: 2, height: 4 }, front, 3, 6);
  return toTile(front);
}

type Area = { x: number; y: number; width: number; height: number };

function copy(sheet: Picture, area: Area, to: Picture, y: number, x = 0): void {
  for (let row = 0; row < area.height; row++) {
    for (let column = 0; column < area.width; column++) {
      const upsideDown = area.y + area.height - 1 - row;
      const at = (upsideDown * sheet.width + area.x + column) * 4;
      put(to, x + column, y + row, [...sheet.data.subarray(at, at + 4)]);
    }
  }
}
