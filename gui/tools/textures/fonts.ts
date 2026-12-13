import opentype, { type Glyph, type Path } from "opentype.js";
import type { Pack } from "./pack.ts";
import { decode, type Picture } from "./tile.ts";

/** A picture of letters in 16 columns, in the order of their character codes. */
type Letters = {
  texture: string;
  cell: { width: number; height: number; margin: number };
  letter: { width: number; height: number };
  isMonospaced: boolean;
};

type Ink = (x: number, y: number) => boolean;

const FONTS: Record<string, Letters> = {
  "minecraft.otf": {
    texture: "minecraft:font/ascii",
    cell: { width: 8, height: 8, margin: 0 },
    letter: { width: 8, height: 8 },
    isMonospaced: false,
  },
  "terminal.otf": {
    texture: "computercraft:gui/term_font",
    cell: { width: 8, height: 11, margin: 1 },
    letter: { width: 6, height: 9 },
    isMonospaced: true,
  },
};

const COLUMNS = 16;
const FIRST_LETTER = "!".charCodeAt(0);
const LAST_LETTER = "~".charCodeAt(0);

// In pixels of the picture. A font's size is 8 of them.
const EM = 8;
const ASCENT = 7;
const DESCENT = 2;
const SPACE = 4;

const UNITS = 128;

/** The game's font, and the one in a turtle's terminal, as web fonts. */
export function fontsOf(pack: Pack): Map<string, Uint8Array> {
  const textures = Object.values(FONTS).map(({ texture }) => texture);
  const pictures = pack.textures(new Set(textures));
  const fonts = new Map<string, Uint8Array>();
  for (const [file, letters] of Object.entries(FONTS)) {
    const png = pictures.get(letters.texture);
    if (png) fonts.set(file, fontFrom(decode(png), letters));
  }
  return fonts;
}

export function fontFrom(picture: Picture, letters: Letters): Uint8Array {
  const { letter, isMonospaced } = letters;
  const space = isMonospaced ? letter.width : SPACE;
  const glyphs = [
    glyph(".notdef", undefined, space, new opentype.Path()),
    glyph("space", " ".charCodeAt(0), space, new opentype.Path()),
  ];
  for (let code = FIRST_LETTER; code <= LAST_LETTER; code++) {
    const ink = inkOf(picture, letters, code);
    const width = isMonospaced ? letter.width : widthOf(ink, letter) + 1;
    glyphs.push(glyph(`letter${code}`, code, width, outlineOf(ink, letter)));
  }
  const font = new opentype.Font({
    familyName: "Pixels",
    styleName: "Regular",
    unitsPerEm: EM * UNITS,
    ascender: ASCENT * UNITS,
    descender: -DESCENT * UNITS,
    glyphs,
  });
  return new Uint8Array(font.toArrayBuffer());
}

function glyph(
  name: string,
  unicode: number | undefined,
  width: number,
  path: Path,
): Glyph {
  return new opentype.Glyph({
    name,
    unicode,
    advanceWidth: width * UNITS,
    path,
  });
}

function inkOf(picture: Picture, { cell, letter }: Letters, code: number): Ink {
  const left = cell.margin + (code % COLUMNS) * cell.width;
  const top = cell.margin + Math.floor(code / COLUMNS) * cell.height;
  return (x, y) => {
    if (x < 0 || y < 0 || x >= letter.width || y >= letter.height) return false;
    const pixel = (top + y) * picture.width + left + x;
    return (picture.data[pixel * 4 + 3] ?? 0) > 0;
  };
}

function widthOf(ink: Ink, { width, height }: Letters["letter"]): number {
  for (let x = width - 1; x >= 0; x--) {
    for (let y = 0; y < height; y++) if (ink(x, y)) return x + 1;
  }
  return 0;
}

/**
 * Walks around the inked pixels, so that a letter is one shape. Drawn pixel by
 * pixel, it would show seams.
 */
function outlineOf(ink: Ink, { width, height }: Letters["letter"]): Path {
  const edges = new Map<string, [x: number, y: number][]>();
  const add = (fromX: number, fromY: number, toX: number, toY: number) => {
    const from = `${fromX},${fromY}`;
    edges.set(from, [...(edges.get(from) ?? []), [toX, toY]]);
  };
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      if (!ink(x, y)) continue;
      if (!ink(x, y - 1)) add(x, y, x + 1, y);
      if (!ink(x + 1, y)) add(x + 1, y, x + 1, y + 1);
      if (!ink(x, y + 1)) add(x + 1, y + 1, x, y + 1);
      if (!ink(x - 1, y)) add(x, y + 1, x, y);
    }
  }

  const path = new opentype.Path();
  for (const [start, ends] of edges) {
    for (let end = ends.pop(); end; end = ends.pop()) {
      const corners = [end];
      while (String(corners.at(-1)) !== start) {
        const next = edges.get(String(corners.at(-1)))?.pop();
        if (!next) break;
        corners.push(next);
      }
      const [first, ...rest] = corners.map(
        ([x, y]) => [x * UNITS, (ASCENT - y) * UNITS] as const,
      );
      if (!first) continue;
      path.moveTo(...first);
      for (const corner of rest) path.lineTo(...corner);
      path.close();
    }
  }
  return path;
}
