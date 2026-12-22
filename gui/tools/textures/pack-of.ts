import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after } from "node:test";
import { zipSync } from "fflate";
import { PNG } from "pngjs";
import { Pack } from "./pack.ts";

// What the tests share.

export const ROCK = [80, 80, 85];
export const FLECK = [60, 220, 210];

const folder = mkdtempSync(join(tmpdir(), "textures-"));
after(() => rmSync(folder, { recursive: true }));
let jars = 0;

/** A pack of one jar, whose texture files are all of plain rock. */
export function packOf(
  files: Record<string, unknown>,
  textures: string[],
): Pack {
  const zipped: Record<string, Uint8Array> = {};
  for (const [path, content] of Object.entries(files)) {
    const isText = typeof content === "string";
    const text = isText ? content : JSON.stringify(content);
    zipped[isText ? path : `${path}.json`] = new TextEncoder().encode(text);
  }
  for (const texture of textures) {
    zipped[`assets/mod/textures/${texture}.png`] = pngOf(16, 16, () => ROCK);
  }
  const jar = join(folder, `${++jars}.jar`);
  writeFileSync(jar, zipSync(zipped));
  return new Pack([jar]);
}

export function pngOf(
  width: number,
  height: number,
  colorAt: (x: number, y: number) => number[],
): Buffer {
  const png = new PNG({ width, height });
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const [r = 0, g = 0, b = 0, opacity = 255] = colorAt(x, y);
      png.data.set([r, g, b, opacity], (y * width + x) * 4);
    }
  }
  return PNG.sync.write(png);
}
