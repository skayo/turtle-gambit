import { PNG } from "pngjs";
import type { Tile } from "../../src/shape.ts";
import { blank, draw, type Picture, TILE_SIZE } from "./tile.ts";

const ACROSS = 256;
const WIDEST = 4;

type Place = { x: number; y: number };

/** Many pictures on one sheet, at several sizes for drawing from farther away. */
export class Sheet {
  private readonly tiles = new Map<string, Tile>();
  private readonly pictures: { tile: Tile; levels: Picture[] }[] = [];
  private readonly free = new Map<number, Place[]>();
  private widestTaken = 0;

  /** The tile with this key, drawn the first time it's asked for. */
  add(key: string, levels: () => Picture[]): Tile {
    const known = this.tiles.get(key);
    if (known) return known;
    const drawn = levels();
    const width = (drawn[0]?.width ?? TILE_SIZE) / TILE_SIZE;
    const { x, y } = this.place(width);
    const tile = [x, y, width] as const;
    this.tiles.set(key, tile);
    this.pictures.push({ tile, levels: drawn });
    return tile;
  }

  png(level: number): Buffer {
    const size = TILE_SIZE >> level;
    const rows = Math.ceil(this.widestTaken / (ACROSS / WIDEST)) * WIDEST;
    const sheet = blank(ACROSS * size, rows * size);
    for (const { tile, levels } of this.pictures) {
      const [column, row] = tile;
      const picture = levels[level];
      if (picture) draw(sheet, picture, column * size, row * size);
    }
    const png = new PNG(sheet);
    png.data = Buffer.from(sheet.data);
    return PNG.sync.write(png);
  }

  // A space is split into four when a smaller picture needs one, so every
  // picture starts at a multiple of its own width and shrinks evenly.
  private place(width: number): Place {
    const free = this.free.get(width)?.pop();
    if (free) return free;
    if (width === WIDEST) {
      const inRow = ACROSS / WIDEST;
      const taken = this.widestTaken++;
      const x = (taken % inRow) * WIDEST;
      return { x, y: Math.floor(taken / inRow) * WIDEST };
    }
    const { x, y } = this.place(width * 2);
    const [right, below] = [x + width, y + width];
    this.free.set(width, [
      { x: right, y: below },
      { x, y: below },
      { x: right, y },
    ]);
    return { x, y };
  }
}
