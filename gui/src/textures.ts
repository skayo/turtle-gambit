import { BlockShapes } from "./block-shapes.ts";
import { itemsIn } from "./botany-pot.ts";
import { carriedItem } from "./carried-item.ts";
import { nameFromId, withNames } from "./names.ts";
import { type Animation, NO_PACK, type PackIndex } from "./pack-index.ts";
import { plainBox, type Quad, quadsOf, WHITE } from "./shape.ts";
import {
  drawSmallBlock,
  FROM_ABOVE,
  IN_INVENTORY,
  type View,
} from "./small-block.ts";
import type { Turtle } from "./turtle.ts";
import type { Block } from "./world.ts";

const FOLDER = "/textures/";
const LEVELS = [0, 1, 2, 3, 4];
const ICON_SIZE = 128;

const PLAIN_TURTLE = quadsOf(
  [plainBox([2, 2, 2], [14, 14, 13]), plainBox([3, 6, 13], [13, 13, 15])],
  [WHITE],
);

/**
 * How blocks, items, and turtles look and what they're called in the game.
 * Without what `npm run textures` makes, a block is a cube in a flat color.
 */
export class Textures {
  readonly blockSheet: readonly ImageBitmap[];
  readonly animations: readonly Animation[];
  readonly shapes: BlockShapes;
  readonly sky: PackIndex["sky"];
  private readonly itemSheet: ImageBitmap | undefined;
  private readonly index: PackIndex;
  private readonly icons = new Map<string, string>();

  private constructor(
    index: PackIndex,
    blockSheet: readonly ImageBitmap[],
    itemSheet?: ImageBitmap,
  ) {
    this.index = index;
    this.blockSheet = blockSheet;
    this.animations = index.animations;
    this.itemSheet = itemSheet;
    this.shapes = new BlockShapes(index);
    this.sky = index.sky;
  }

  static async load(): Promise<Textures> {
    const response = await fetch(`${FOLDER}index.json`);
    const isMade = response.headers.get("content-type")?.includes("json");
    if (!response.ok || !isMade) return new Textures(NO_PACK, await whites());

    const [index, itemSheet, ...blockSheet] = await Promise.all([
      response.json() as Promise<PackIndex>,
      picture("items.png"),
      ...LEVELS.map((level) => picture(`blocks-${level}.png`)),
    ]);
    // One from before the page knew something new lacks that part.
    return new Textures({ ...NO_PACK, ...index }, blockSheet, itemSheet);
  }

  nameOf(id: string): string {
    return this.index.names[id] ?? nameFromId(id);
  }

  /** What grows in a pot, or nothing. */
  nameOfPlantIn(block: Block): string {
    const seed = itemsIn(block)?.seed;
    return seed ? this.nameOf(seed) : "";
  }

  /** A text with the game's names in place of the IDs in it. */
  withNames(text: string): string {
    return withNames(text, (id) => this.nameOf(id));
  }

  /** A turtle that faces north, with what it carries at its sides. */
  turtleOf({
    isAdvanced,
    upgrades,
  }: Pick<Turtle, "isAdvanced" | "upgrades">): readonly Quad[] {
    const name = `computercraft:turtle_${isAdvanced ? "advanced" : "normal"}`;
    const body = this.index.blocks[name]
      ? this.shapes.at({ name, state: { facing: "north" } }, ORIGIN).quads
      : PLAIN_TURTLE;
    const carried = (["left", "right"] as const).flatMap((side) => {
      const item = upgrades[side];
      if (!item) return [];
      const picture = this.pixelsOf(item);
      const flat = picture ? carriedItem(picture, side) : [];
      return this.shapes.asUpgrade(item, side) ?? flat;
    });
    return [...body, ...carried];
  }

  /** A picture of an item or a block, as it looks in an inventory. */
  iconOf(id: string): string {
    return this.icon(id, (pen) => {
      const item = this.index.items[id];
      if (item && this.itemSheet) {
        const [x, y] = [item[0] * 16, item[1] * 16];
        pen.imageSmoothingEnabled = false;
        pen.drawImage(this.itemSheet, x, y, 16, 16, 0, 0, ICON_SIZE, ICON_SIZE);
      } else {
        this.drawQuads(pen, this.shapes.asItem(id), IN_INVENTORY);
      }
    });
  }

  /** A turtle and what it carries, seen from above, with its front at the top. */
  iconOfTurtle(turtle: Pick<Turtle, "isAdvanced" | "upgrades">): string {
    const { isAdvanced, upgrades } = turtle;
    return this.icon(JSON.stringify([isAdvanced, upgrades]), (pen) =>
      this.drawQuads(pen, this.turtleOf(turtle), FROM_ABOVE),
    );
  }

  private icon(
    key: string,
    draw: (pen: CanvasRenderingContext2D) => void,
  ): string {
    const known = this.icons.get(key);
    if (known) return known;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = ICON_SIZE;
    draw(canvas.getContext("2d") as CanvasRenderingContext2D);
    const icon = `url(${canvas.toDataURL()})`;
    this.icons.set(key, icon);
    return icon;
  }

  private drawQuads(
    pen: CanvasRenderingContext2D,
    quads: readonly Quad[],
    view: View,
  ): void {
    const [sheet] = this.blockSheet;
    pen.imageSmoothingEnabled = false;
    if (sheet) drawSmallBlock(pen, quads, sheet, view);
  }

  private pixelsOf(item: string): ImageData | undefined {
    const tile = this.index.items[item];
    if (!tile || !this.itemSheet) return undefined;
    const pen = new OffscreenCanvas(16, 16).getContext("2d");
    const [x, y] = [tile[0] * 16, tile[1] * 16];
    pen?.drawImage(this.itemSheet, x, y, 16, 16, 0, 0, 16, 16);
    return pen?.getImageData(0, 0, 16, 16);
  }
}

const ORIGIN = { x: 0, y: 0, z: 0 };

/** A sheet that holds only the white tile. */
function whites(): Promise<ImageBitmap[]> {
  return Promise.all(
    LEVELS.map((level) => {
      const size = 16 >> level;
      const white = new Uint8ClampedArray(size * size * 4).fill(255);
      return createImageBitmap(new ImageData(white, size));
    }),
  );
}

async function picture(file: string): Promise<ImageBitmap> {
  const response = await fetch(FOLDER + file);
  return createImageBitmap(await response.blob(), {
    colorSpaceConversion: "none",
    // So that the color of a hole never bleeds into its edge from far away.
    premultiplyAlpha: "premultiply",
  });
}
