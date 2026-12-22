import type { PackIndex } from "../../src/pack-index.ts";
import type { Pack } from "./pack.ts";
import type { Sheet } from "./sheet.ts";
import { decode, type Picture, shrinking, toTile } from "./tile.ts";

const SUN = "minecraft:environment/sun";
const CLOUDS = "minecraft:environment/clouds";

/** The game's sun and clouds, with the sun drawn onto a sheet. */
export function skyOf(pack: Pack, sheet: Sheet): PackIndex["sky"] {
  const files = pack.textures([SUN, CLOUDS]);
  const [sun, clouds] = [files.get(SUN), files.get(CLOUDS)];
  if (!sun || !clouds) return undefined;
  const spot = sheet.add(SUN, () => shrinking(toTile(decode(sun))));
  return { sun: [...spot, 0], clouds: rowsOf(decode(clouds)) };
}

/** Each pixel of the picture is one piece of cloud, or a gap if it's clear. */
function rowsOf({ width, height, data }: Picture): string[] {
  return Array.from({ length: height }, (_, y) =>
    Array.from({ length: width }, (_, x) =>
      data[(y * width + x) * 4 + 3] ? "#" : " ",
    ).join(""),
  );
}
