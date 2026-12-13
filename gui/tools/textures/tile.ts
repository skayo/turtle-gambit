import { PNG } from "pngjs";
import { GROUND_PALE } from "../../src/pale.ts";

export const TILE_SIZE = 16;
export const LEVELS = [0, 1, 2, 3, 4];
const WIDEST_TILE = 64;

export type Picture = {
  width: number;
  height: number;
  /** Red, green, blue, and opacity of each pixel, from 0 to 255. */
  data: Uint8Array;
};
type Color = readonly [number, number, number];

const FOLIAGE: Color = [121, 178, 80];
const PALE = 0.6;

export function decode(png: Uint8Array): Picture {
  return PNG.sync.read(Buffer.from(withoutTrailer(png)));
}

// Some mods' files carry stray bytes after the PNG's last chunk, which the game
// ignores and pngjs refuses.
function withoutTrailer(png: Uint8Array): Uint8Array {
  const last = Buffer.from(png).indexOf("IEND");
  return last === -1 ? png : png.subarray(0, last + "IEND".length + 4);
}

export function blank(width: number, height = width): Picture {
  return { width, height, data: new Uint8Array(width * height * 4) };
}

/**
 * The picture as one tile, as sharp as the sheet has room for. An animation
 * stacks its frames, so the first counts.
 */
export function toTile(picture: Picture, widest = WIDEST_TILE): Picture {
  const frame = Math.min(picture.width, picture.height);
  let size = TILE_SIZE;
  while (size * 2 <= Math.min(frame, widest)) size *= 2;
  return scaled({ ...picture, height: frame }, size);
}

/** Averages the pixels that land on each other, each by how opaque it is. */
export function scaled(from: Picture, size: number): Picture {
  const to = blank(size);
  const span = (i: number, length: number) => {
    const start = Math.floor((i * length) / size);
    return [start, Math.max(start + 1, Math.ceil(((i + 1) * length) / size))];
  };
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const [left, right] = span(x, Math.min(from.width, from.height));
      const [top, bottom] = span(y, from.height);
      put(
        to,
        x,
        y,
        average(from, left ?? 0, top ?? 0, right ?? 1, bottom ?? 1),
      );
    }
  }
  return to;
}

/** Colors a texture that the game ships in gray and tints by biome. */
export function tinted(tile: Picture, tint: Color = FOLIAGE): Picture {
  if (!isGray(tile)) return tile;
  return mapPixels(tile, (pixel) => [
    ...tint.map((channel, i) => (channel * (pixel[i] ?? 0)) / 255),
    pixel[3] ?? 255,
  ]);
}

/** Fills the see through parts with a pale shade of the rest, as glass looks. */
export function opaque(tile: Picture): Picture {
  const [r, g, b] = averageOf(tile);
  const behind = [r, g, b].map((channel) => mix(channel ?? 255, 255, PALE));
  return mapPixels(tile, (pixel) => {
    const opacity = (pixel[3] ?? 255) / 255;
    const over = behind.map((c, i) => mix(c, pixel[i] ?? c, opacity));
    return [...over, 255];
  });
}

/** The tile at each level, half as wide every time, for drawing it farther away. */
export function shrinking(tile: Picture): Picture[] {
  return LEVELS.map((level) => scaled(tile, tile.width >> level));
}

/**
 * An ore as the map draws it. Its rock is as pale as the ground around it, and
 * its flecks keep their color. Farther away the flecks take over, since an even
 * mix would be as gray as the rock.
 */
export function shrinkingOre(ore: Picture): Picture[] {
  const usual = median(pixelsOf(ore).map(brightness));
  const fleck = (pixel: readonly number[]) => {
    const standsOut = chroma(pixel) + Math.abs(brightness(pixel) - usual) / 2;
    return Math.min(Math.max((standsOut - 25) / 35, 0), 1);
  };
  const brightestFlecks = mapPixels(ore, (pixel) => [
    ...pixel.slice(0, 3),
    fleck(pixel) * Math.min(chroma(pixel) + 20, 255),
  ]);
  const fleckColor = averageOf(brightestFlecks);
  const onPaleRock = mapPixels(ore, (pixel) => {
    const pale = GROUND_PALE * (1 - fleck(pixel));
    return [...pixel.slice(0, 3).map((c) => mix(c, 255, pale)), 255];
  });

  const fleckShare = [0, 0.65, 1, 1, 1];
  return shrinking(onPaleRock).map((smaller, level) =>
    mapPixels(smaller, (pixel) => [
      ...[0, 1, 2].map((c) =>
        mix(pixel[c] ?? 0, fleckColor[c] ?? 0, fleckShare[level] ?? 1),
      ),
      255,
    ]),
  );
}

export function draw(onto: Picture, picture: Picture, x: number, y: number) {
  for (let row = 0; row < picture.height; row++) {
    const start = row * picture.width * 4;
    const line = picture.data.subarray(start, start + picture.width * 4);
    onto.data.set(line, ((y + row) * onto.width + x) * 4);
  }
}

/** Lays a picture over another, letting what's behind show through. */
export function over(below: Picture, above: Picture): Picture {
  const pixels = pixelsOf(above);
  let i = 0;
  return mapPixels(below, (pixel) => {
    const top = pixels[i++] ?? pixel;
    const opacity = (top[3] ?? 0) / 255;
    const mixed = [0, 1, 2].map((c) =>
      mix(pixel[c] ?? 0, top[c] ?? 0, opacity),
    );
    return [...mixed, Math.max(pixel[3] ?? 0, top[3] ?? 0)];
  });
}

function average(
  { width, data }: Picture,
  left: number,
  top: number,
  right: number,
  bottom: number,
): number[] {
  const sum = [0, 0, 0];
  let opacity = 0;
  for (let y = top; y < bottom; y++) {
    for (let x = left; x < right; x++) {
      const at = (y * width + x) * 4;
      const alpha = data[at + 3] ?? 0;
      opacity += alpha;
      for (let c = 0; c < 3; c++) {
        sum[c] = (sum[c] ?? 0) + (data[at + c] ?? 0) * alpha;
      }
    }
  }
  if (opacity === 0) return [0, 0, 0, 0];
  const count = (right - left) * (bottom - top);
  return [...sum.map((channel) => channel / opacity), opacity / count];
}

function averageOf(picture: Picture): number[] {
  return average(picture, 0, 0, picture.width, picture.height);
}

function pixelsOf({ data }: Picture): number[][] {
  return Array.from({ length: data.length / 4 }, (_, i) => [
    ...data.subarray(i * 4, i * 4 + 4),
  ]);
}

function mapPixels(
  picture: Picture,
  change: (pixel: readonly number[]) => readonly number[],
): Picture {
  const data = new Uint8Array(pixelsOf(picture).flatMap((p) => change(p)));
  return { ...picture, data };
}

export function put(
  picture: Picture,
  x: number,
  y: number,
  pixel: number[],
): void {
  picture.data.set(pixel, (y * picture.width + x) * 4);
}

function isGray(tile: Picture): boolean {
  return pixelsOf(tile).every((pixel) => chroma(pixel) < 12);
}

function chroma([r = 0, g = 0, b = 0]: readonly number[]): number {
  return Math.max(r, g, b) - Math.min(r, g, b);
}

function brightness([r = 0, g = 0, b = 0]: readonly number[]): number {
  return 0.3 * r + 0.59 * g + 0.11 * b;
}

function median(values: number[]): number {
  return values.toSorted((a, b) => a - b)[values.length >> 1] ?? 0;
}

function mix(from: number, to: number, share: number): number {
  return from + (to - from) * share;
}
