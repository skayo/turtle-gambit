import { PNG } from "pngjs";
import { CLEAR, HOLES, OPAQUE, type Point } from "../../src/shape.ts";
import type { Json } from "./pack.ts";

export const TILE_SIZE = 16;
export const LEVELS = [0, 1, 2, 3, 4];
const WIDEST_TILE = 64;

export type Picture = {
  width: number;
  height: number;
  /** Red, green, blue, and opacity of each pixel, from 0 to 255. */
  data: Uint8Array;
};

/** A picture that shows for some of the game's ticks, and its number in its file. */
export type Frame = { picture: Picture; number: number; ticks: number };

// How many pictures a block that joins up with its neighbors keeps in one file,
// across and down. The first is for a block that stands alone.
const JOINED_LAYOUTS: Record<string, [across: number, down: number]> = {
  full: [8, 8],
  simple: [4, 4],
  pieced: [5, 1],
  horizontal: [4, 1],
  vertical: [1, 4],
};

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
 * The pictures that a file shows, in order and each for some ticks, going by the
 * notes beside it. Most files hold a single picture.
 */
export function framesOf(
  file: Picture,
  notes?: Json,
): readonly [Frame, ...Frame[]] {
  const { width, height } = file;
  const alone = (picture: Picture): [Frame] => [
    { picture, number: 0, ticks: 1 },
  ];
  if (notes?.fusion?.type === "connecting") {
    const [across, down] = JOINED_LAYOUTS[notes.fusion.layout ?? "full"] ?? [
      1, 1,
    ];
    return alone(cut(file, 0, width / across, height / down));
  }
  if (!notes?.animation) return alone(file);

  const { frametime = 1, frames: listed = [], ...size } = notes.animation;
  const square = Math.min(width, height);
  const across = size.width > 0 ? size.width : square;
  const down = size.height > 0 ? size.height : square;
  const count = Math.floor(width / across) * Math.floor(height / down);
  const order: Json[] = listed.length > 0 ? listed : [...Array(count).keys()];
  const [first, ...others] = order
    .map((frame) => ({
      number: frame.index ?? frame,
      ticks: Math.max(Math.trunc(frame.time ?? frametime), 1),
    }))
    .filter(({ number }) => number < count)
    .map((frame) => ({
      ...frame,
      picture: cut(file, frame.number, across, down),
    }));
  return first ? [first, ...others] : alone(file);
}

/** The picture as a square tile, as sharp as the sheet has room for. */
export function toTile(picture: Picture, widest = WIDEST_TILE): Picture {
  const longest = Math.max(picture.width, picture.height);
  let size = TILE_SIZE;
  while (size * 2 <= Math.min(longest, widest)) size *= 2;
  return scaled(picture, size);
}

/** Averages the pixels that land on each other, each by how opaque it is. */
export function scaled(from: Picture, size: number): Picture {
  const to = blank(size);
  const span = (i: number, length: number): [number, number] => {
    const start = Math.floor((i * length) / size);
    return [start, Math.max(start + 1, Math.ceil(((i + 1) * length) / size))];
  };
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const [left, right] = span(x, from.width);
      const [top, bottom] = span(y, from.height);
      const pixel = average(from, left, top, right, bottom);
      to.data.set(pixel, (y * size + x) * 4);
    }
  }
  return to;
}

/**
 * The tile at each level, half as wide every time, for drawing it farther away.
 * What's thin, such as a torch, fades as it shrinks, so it's made more opaque.
 */
export function shrinking(tile: Picture): Picture[] {
  return LEVELS.map((level) => {
    const smaller = scaled(tile, tile.width >> level);
    for (let i = 3; i < smaller.data.length; i += 4) {
      const opacity = (smaller.data[i] ?? 0) * (1 + level / 3);
      smaller.data[i] = Math.min(opacity, 255);
    }
    return smaller;
  });
}

/** Whether nothing shows through a picture, its holes do, or all of it. */
export function seeThrough({ data }: Picture): number {
  let [gone, faint] = [0, 0];
  for (let i = 3; i < data.length; i += 4) {
    const opacity = data[i] ?? 255;
    if (opacity < 10) gone++;
    else if (opacity < 245) faint++;
  }
  const pixels = data.length / 4;
  if (faint > pixels / 20) return CLEAR;
  return gone > 0 ? HOLES : OPAQUE;
}

/** Whether the game means to color a picture in. */
export function isGray({ data }: Picture): boolean {
  for (let i = 0; i < data.length; i += 4) {
    const [r = 0, g = 0, b = 0, opacity = 0] = data.subarray(i, i + 4);
    const isColored = Math.max(r, g, b) - Math.min(r, g, b) >= 12;
    if (isColored && opacity > 0) return false;
  }
  return true;
}

/** A gray picture in some color. */
export function coloredIn(picture: Picture, color: Point): Picture {
  const data = picture.data.map((value, i) => value * (color[i % 4] ?? 1));
  return { ...picture, data };
}

export function draw(onto: Picture, picture: Picture, x: number, y: number) {
  for (let row = 0; row < picture.height; row++) {
    const start = row * picture.width * 4;
    const line = picture.data.subarray(start, start + picture.width * 4);
    onto.data.set(line, ((y + row) * onto.width + x) * 4);
  }
}

/** Lays a picture over another of its size, letting what's behind show through. */
export function over(below: Picture, above: Picture): Picture {
  const data = new Uint8Array(below.data);
  for (let i = 0; i < data.length; i += 4) {
    const share = (above.data[i + 3] ?? 0) / 255;
    for (let c = i; c < i + 3; c++) {
      data[c] = (data[c] ?? 0) * (1 - share) + (above.data[c] ?? 0) * share;
    }
    data[i + 3] = Math.max(data[i + 3] ?? 0, above.data[i + 3] ?? 0);
  }
  return { ...below, data };
}

/** One of the pictures of a size that a file holds, counted along each row. */
function cut(
  file: Picture,
  number: number,
  width: number,
  height: number,
): Picture {
  const piece = blank(Math.max(width | 0, 1), Math.max(height | 0, 1));
  const inRow = Math.floor(file.width / piece.width);
  const left = (number % inRow) * piece.width;
  const top = Math.floor(number / inRow) * piece.height;
  for (let row = 0; row < piece.height; row++) {
    const start = ((top + row) * file.width + left) * 4;
    const line = file.data.subarray(start, start + piece.width * 4);
    piece.data.set(line, row * piece.width * 4);
  }
  return piece;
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
