import { PNG } from "pngjs";
import { blank, draw, type Picture, TILE_SIZE } from "./tile.ts";

const ACROSS = 256;
/** Enough for the largest picture that a model in code needs whole. */
const WIDEST = 16;

type Place = { x: number; y: number };
/** Where a picture is, counted in 16 pixels. */
type Spot = readonly [column: number, row: number, width: number];

/** Many pictures on one sheet, at several sizes for drawing from farther away. */
export class Sheet {
  private readonly spots = new Map<string, Spot>();
  private readonly pictures: { spot: Spot; levels: Picture[] }[] = [];
  private readonly free = new Map<number, Place[]>();
  private widestTaken = 0;

  /** Where the picture with this key is, drawn the first time it's asked for. */
  add(key: string, levels: () => Picture[]): Spot {
    const known = this.spots.get(key);
    if (known) return known;
    const drawn = levels();
    const width = (drawn[0]?.width ?? TILE_SIZE) / TILE_SIZE;
    const { x, y } = this.place(width);
    const spot = [x, y, width] as const;
    this.spots.set(key, spot);
    this.pictures.push({ spot, levels: drawn });
    return spot;
  }

  png(level: number): Buffer {
    const size = TILE_SIZE >> level;
    const rows = Math.ceil(this.widestTaken / (ACROSS / WIDEST)) * WIDEST;
    const sheet = blank(ACROSS * size, rows * size);
    for (const { spot, levels } of this.pictures) {
      const [column, row] = spot;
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
