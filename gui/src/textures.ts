import { flatColorOf, looksLikeGround } from "./colors.ts";
import { nameFromId } from "./names.ts";

const FOLDER = "/textures/";
const LEVELS = [0, 1, 2, 3, 4];
const WHITE = 0;
const ICON_SIZE = 48;

type Tiles = readonly [top: number, side: number, bottom: number];
type Matrix = [number, number, number, number, number, number];

type Index = {
  blocks: Record<string, Tiles>;
  /** The ores again, with their rock as pale as the map draws the ground. */
  ores: Record<string, Tiles>;
  blockTilesAcross: number;
  items: Record<string, number>;
  itemTilesAcross: number;
  ground: string[];
  names: Record<string, string>;
};

export type Look = {
  tiles: Tiles;
  color: string;
  isGround: boolean;
};

/**
 * How blocks and items look and what they're called in the game. Without the
 * sheets that `npm run textures` makes, a block is a flat color.
 */
export class Textures {
  readonly blockSheet: readonly ImageBitmap[];
  readonly tilesAcross: number;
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
    this.tilesAcross = index.blockTilesAcross;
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
    const tiles = this.index.ores[block] ?? this.index.blocks[block];
    return tiles
      ? { tiles, color: "#ffffff", isGround: this.ground.has(block) }
      : {
          tiles: [WHITE, WHITE, WHITE],
          color: flatColorOf(block),
          isGround: looksLikeGround(block),
        };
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
    if (item !== undefined && this.itemSheet) {
      const [x, y] = placeOf(item, this.index.itemTilesAcross);
      pen.drawImage(this.itemSheet, x, y, 16, 16, 0, 0, ICON_SIZE, ICON_SIZE);
      return;
    }

    const [top, side] = this.index.blocks[id] ?? [WHITE, WHITE];
    const faces: { tile: number; shade: number; flatten: Matrix }[] = [
      { tile: top, shade: 0, flatten: [21, -10.5, 21, 10.5, 3, 12.5] },
      { tile: side, shade: 0.2, flatten: [21, 10.5, 0, 23, 3, 12.5] },
      { tile: side, shade: 0.4, flatten: [21, -10.5, 0, 23, 24, 23] },
    ];
    for (const { tile, shade, flatten } of faces) {
      pen.setTransform(...flatten);
      const sheet = this.blockSheet[0];
      if (sheet && tile !== WHITE) {
        const [x, y] = placeOf(tile, this.tilesAcross);
        pen.drawImage(sheet, x, y, 16, 16, 0, 0, 1, 1);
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
      blockTilesAcross: 1,
      items: {},
      itemTilesAcross: 1,
      ores: {},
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

function placeOf(tile: number, across: number): [x: number, y: number] {
  return [(tile % across) * 16, Math.floor(tile / across) * 16];
}
