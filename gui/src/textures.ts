import { flatColorOf, looksLikeGround } from "./colors.ts";
import { nameFromId } from "./names.ts";
import { boxQuads, type Quad, type Tile, WHITE } from "./shape.ts";

const FOLDER = "/textures/";
const LEVELS = [0, 1, 2, 3, 4];
const ICON_SIZE = 96;

type Tiles = readonly [top: Tile, side: Tile, bottom: Tile];
type Matrix = [number, number, number, number, number, number];

type Index = {
  blocks: Record<string, Tiles>;
  /** The ores again, with their rock as pale as the four cube views draw it. */
  ores: Record<string, Tiles>;
  turtles: Record<string, Quad[]>;
  items: Record<string, Tile>;
  ground: string[];
  names: Record<string, string>;
};

export type Look = {
  tiles: Tiles;
  paleTiles: Tiles;
  color: string;
  isGround: boolean;
};

const PLAIN_TURTLE = [
  ...boxQuads([2 / 16, 2 / 16, 2 / 16], [14 / 16, 14 / 16, 13 / 16]),
  ...boxQuads([3 / 16, 6 / 16, 13 / 16], [13 / 16, 13 / 16, 15 / 16]),
];

/**
 * How blocks and items look and what they're called in the game. Without the
 * sheets that `npm run textures` makes, a block is a flat color.
 */
export class Textures {
  readonly blockSheet: readonly ImageBitmap[];
  private readonly itemSheet: ImageBitmap | undefined;
  private readonly index: Index;
  private readonly ground: ReadonlySet<string>;
  private readonly icons = new Map<string, string>();

  private constructor(
    index: Index,
    blockSheet: readonly ImageBitmap[],
    itemSheet?: ImageBitmap,
  ) {
    this.index = index;
    this.blockSheet = blockSheet;
    this.itemSheet = itemSheet;
    this.ground = new Set(index.ground);
  }

  static async load(): Promise<Textures> {
    const response = await fetch(`${FOLDER}index.json`);
    const isMade = response.headers.get("content-type")?.includes("json");
    if (!response.ok || !isMade) return Textures.flat();

    const [index, itemSheet, ...blockSheet] = await Promise.all([
      response.json() as Promise<Index>,
      picture("items.png"),
      ...LEVELS.map((level) => picture(`blocks-${level}.png`)),
    ]);
    return new Textures(index, blockSheet, itemSheet);
  }

  /** How the map draws a block. */
  lookOf(block: string): Look {
    const tiles = this.index.blocks[block];
    if (tiles) {
      return {
        tiles,
        paleTiles: this.index.ores[block] ?? tiles,
        color: "#ffffff",
        isGround: this.ground.has(block),
      };
    }
    return {
      tiles: [WHITE, WHITE, WHITE],
      paleTiles: [WHITE, WHITE, WHITE],
      color: flatColorOf(block),
      isGround: looksLikeGround(block),
    };
  }

  turtleShape(isAdvanced: boolean): readonly Quad[] {
    const kind = isAdvanced ? "advanced" : "normal";
    return this.index.turtles[`computercraft:turtle_${kind}`] ?? PLAIN_TURTLE;
  }

  /** The pixels of an item's flat picture, if it has one. */
  pixelsOf(item: string): ImageData | undefined {
    const tile = this.index.items[item];
    if (!tile || !this.itemSheet) return undefined;
    const pen = new OffscreenCanvas(16, 16).getContext("2d");
    const [x, y] = [tile[0] * 16, tile[1] * 16];
    pen?.drawImage(this.itemSheet, x, y, 16, 16, 0, 0, 16, 16);
    return pen?.getImageData(0, 0, 16, 16);
  }

  nameOf(id: string): string {
    return this.index.names[id] ?? nameFromId(id);
  }

  /** A picture of an item or a block, as it looks in an inventory. */
  iconOf(id: string): string {
    const known = this.icons.get(id);
    if (known) return known;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = ICON_SIZE;
    const pen = canvas.getContext("2d") as CanvasRenderingContext2D;
    pen.imageSmoothingEnabled = false;
    this.drawIcon(pen, id);
    const icon = `url(${canvas.toDataURL()})`;
    this.icons.set(id, icon);
    return icon;
  }

  private drawIcon(pen: CanvasRenderingContext2D, id: string): void {
    const item = this.index.items[id];
    if (item && this.itemSheet) {
      drawTile(pen, this.itemSheet, item, ICON_SIZE);
      return;
    }

    const [top, side] = this.index.blocks[id] ?? [WHITE, WHITE];
    const faces: { tile: Tile; shade: number; flatten: Matrix }[] = [
      { tile: top, shade: 0, flatten: [42, -21, 42, 21, 6, 25] },
      { tile: side, shade: 0.2, flatten: [42, 21, 0, 46, 6, 25] },
      { tile: side, shade: 0.4, flatten: [42, -21, 0, 46, 48, 46] },
    ];
    for (const { tile, shade, flatten } of faces) {
      pen.setTransform(...flatten);
      const sheet = this.blockSheet[0];
      if (sheet && tile !== WHITE) {
        drawTile(pen, sheet, tile, 1);
      } else {
        pen.fillStyle = flatColorOf(id);
        pen.fillRect(0, 0, 1, 1);
      }
      pen.fillStyle = `rgb(0 0 0 / ${shade})`;
      pen.fillRect(0, 0, 1, 1);
    }
  }

  private static async flat(): Promise<Textures> {
    const blockSheet = await Promise.all(
      LEVELS.map((level) => {
        const size = 16 >> level;
        const white = new Uint8ClampedArray(size * size * 4).fill(255);
        return createImageBitmap(new ImageData(white, size));
      }),
    );
    const index: Index = {
      blocks: {},
      ores: {},
      turtles: {},
      items: {},
      ground: [],
      names: {},
    };
    return new Textures(index, blockSheet);
  }
}

async function picture(file: string): Promise<ImageBitmap> {
  const response = await fetch(FOLDER + file);
  return createImageBitmap(await response.blob(), {
    colorSpaceConversion: "none",
    premultiplyAlpha: "none",
  });
}

function drawTile(
  pen: CanvasRenderingContext2D,
  sheet: ImageBitmap,
  [column, row, width]: Tile,
  size: number,
): void {
  const pixels = width * 16;
  const [x, y] = [column * 16, row * 16];
  pen.drawImage(sheet, x, y, pixels, pixels, 0, 0, size, size);
}
