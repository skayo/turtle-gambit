import { type Choice, choicesFor, pickAt } from "./block-rules.ts";
import { itemsIn, plantIn, soilIn } from "./botany-pot.ts";
import { colorOf } from "./colors.ts";
import { type Liquid, liquidFaces } from "./liquids.ts";
import { offTheWall } from "./names.ts";
import type { InPot, ModelPicture, PackIndex } from "./pack-index.ts";
import {
  DIRECTIONS,
  type Direction,
  OPAQUE,
  opposite,
  type Point,
  plainBox,
  type Quad,
  quadsOf,
  rgb,
  sideOf,
  type Turn,
  WHITE,
  WHOLE_BLOCK,
} from "./shape.ts";
import { tintOf } from "./tints.ts";
import type { Block, Position } from "./world.ts";

/** A block's parts, each a choice of models, and the shapes they've made. */
type Look = {
  /** The block whose pictures it has. */
  pictured: Block;
  parts: Choice[][];
  shapes: Map<string, Shape>;
  liquid: Liquid | undefined;
};

type BesideAt = (side: Direction) => Block | null | undefined;

const ANYWHERE: Position = { x: 0, y: 0, z: 0 };
const WATER = "minecraft:water";
const ALWAYS_IN_WATER =
  /^minecraft:(bubble_column|(tall_)?seagrass|kelp(_plant)?)$/;

/** The shape that each block has in the game, in its state and where it stands. */
export class BlockShapes {
  private readonly index: PackIndex;
  private readonly looks = new Map<string, Look>();
  private readonly lookOfBlock = new WeakMap<Block, Look>();

  constructor(index: PackIndex) {
    this.index = index;
  }

  /**
   * The game varies some blocks by where they stand, such as turning stone, and
   * cables by what is beside them.
   */
  at(block: Block, position: Position, besideAt?: BesideAt): Shape {
    const { pictured, parts, shapes } = this.lookOf(
      this.joinedUp(block, besideAt),
    );
    const chance = chanceAt(position);
    const picked = parts.map((choices) => pickAt(choices, chance));
    const key = parts
      .map((part, i) => part.indexOf(picked[i] as Choice))
      .join();
    const known = shapes.get(key);
    if (known) return known;
    const shape = new Shape(this.draw(pictured, picked));
    shapes.set(key, shape);
    return shape;
  }

  /** The liquid in a block's space, such as what a waterlogged fence stands in. */
  liquidIn(block: Block): Liquid | undefined {
    return this.lookOf(block).liquid;
  }

  /** All the faces of a block that has nothing but walls around it. */
  alone(block: Block): readonly Quad[] {
    const { quads } = this.at(block, ANYWHERE);
    const liquid = this.liquidIn(block);
    if (quads.length > 0 || !liquid) return quads;
    return liquidFaces(liquid, (x, y, z) =>
      x || y || z ? undefined : liquid.amount,
    );
  }

  /** Whether a block fills its whole space and nothing shows through it. */
  isSolid(block: Block): boolean {
    const [shape] = this.lookOf(block).shapes.values();
    return (shape ?? this.at(block, ANYWHERE)).isSolid;
  }

  /** An item's small block, turned as it lies in an inventory, if it has one. */
  asItem(id: string): readonly Quad[] {
    const block = { name: id, state: {} };
    const [model = -1, y = 0, x = 0] = this.index.blockItems[id] ?? [];
    const own = this.model(model, { x, y }, this.tintOf(block));
    return own.length > 0 ? own : this.alone(block);
  }

  /** What a turtle carries on one side, if that has a model of its own. */
  asUpgrade(item: string, side: "left" | "right"): readonly Quad[] | undefined {
    const models = this.index.upgrades[item];
    return models && this.model(models[side]);
  }

  /** A block with arms, in the state that says where it reaches out with them. */
  private joinedUp(block: Block, besideAt: BesideAt = () => null): Block {
    if (!this.index.joining[block.name]?.hasArms) return block;
    const joined = DIRECTIONS.map((side) => {
      const network = this.networkAt(side, block);
      const beside = network && besideAt(side);
      const isJoined =
        beside && this.networkAt(opposite(side), beside) === network;
      return [`joined_${side}`, Boolean(isJoined)];
    });
    const state = { ...block.state, ...Object.fromEntries(joined) };
    return { name: block.name, state };
  }

  /** A cable with something at its end, such as an importer, has no joint there. */
  private networkAt(
    side: Direction,
    { name, state }: Block,
  ): string | undefined {
    const { network, hasArms } = this.index.joining[name] ?? {};
    return hasArms && state.direction === side ? undefined : network;
  }

  private lookOf(block: Block): Look {
    const known = this.lookOfBlock.get(block);
    if (known) return known;
    const key = block.name + JSON.stringify(block.state);
    const pictured = this.picturedAs(block);
    const look = this.looks.get(key) ?? {
      pictured,
      parts: this.partsOf(pictured),
      shapes: new Map(),
      liquid: this.liquidOf(block),
    };
    this.looks.set(key, look);
    this.lookOfBlock.set(block, look);
    return look;
  }

  /** A lantern that a mod put on a wall looks like one that hangs, if it has no pictures. */
  private picturedAs(block: Block): Block {
    const name = offTheWall(block.name);
    if (this.index.blocks[block.name] || !this.index.blocks[name]) return block;
    return { name, state: { ...block.state, hanging: true } };
  }

  private partsOf({ name, state }: Block): Choice[][] {
    const [rules = -1] = this.index.blocks[name] ?? [];
    const own = this.index.rules[rules];
    return own ? choicesFor(own, state).filter((part) => part.length > 0) : [];
  }

  private liquidOf({ name, state }: Block): Liquid | undefined {
    const isInWater = state.waterlogged === true || ALWAYS_IN_WATER.test(name);
    const liquid = isInWater ? WATER : name;
    const pictures = this.index.liquids[liquid];
    if (!pictures) return undefined;
    const { still, flowing, isTinted } = pictures;
    // A source is level 0, what flows from it is 1 to 7, and more means it falls.
    const level = isInWater ? 0 : Number(state.level ?? 0);
    return {
      name: liquid,
      amount: level < 8 ? 8 - level : 8,
      still: this.index.tiles[still] ?? WHITE,
      flowing: this.index.tiles[flowing] ?? WHITE,
      color: isTinted ? tintOf({ name: liquid, state: {} }) : [1, 1, 1],
    };
  }

  private draw(block: Block, picked: readonly Choice[]): Quad[] {
    if (this.index.invisible.includes(block.name)) return [];
    const [, ...models] = this.index.blocks[block.name] ?? [];
    const tint = this.tintOf(block);
    const quads = picked.flatMap((choice) =>
      this.model(models[choice.model] ?? -1, choice, tint),
    );
    return quads.length > 0 || block.name in this.index.liquids
      ? [...quads, ...this.insidePot(block)]
      : plainCube(colorOf(block.name));
  }

  /** The soil in a pot, and what grows there. */
  private insidePot(pot: Block): Quad[] {
    const items = itemsIn(pot);
    if (!items) return [];
    const { soil, seed = "" } = items;
    const { soils, plants } = this.index.pots;
    const plant = plants[seed] ?? [];
    // A plant that grows on what isn't a soil elsewhere shows that whole block.
    const ownBlock = plant.length > 0 && soil in this.index.blocks;
    const ground = soils[soil] ?? (ownBlock && { block: soil, state: {} });
    return [
      ...(ground
        ? soilIn(ground, this.shownInPot(ground), pot.state.facing)
        : []),
      ...plantIn(plant, (piece) => this.shownInPot(piece)),
    ];
  }

  private shownInPot({ block: name, state }: InPot): readonly Quad[] {
    const block = { name, state };
    const liquid = name in this.index.liquids && this.liquidIn(block);
    return liquid
      ? plainCube(liquid.color, liquid.still)
      : this.at(block, ANYWHERE).quads;
  }

  private tintOf(block: Block): Point {
    const own = this.index.tints[block.name];
    return own === undefined ? tintOf(block) : rgb(own);
  }

  private model(model: number, turn?: Turn, tint?: Point): Quad[] {
    const [shape = -1, ...pictures] = this.index.models[model] ?? [];
    return quadsOf(
      this.index.shapes[shape] ?? [],
      pictures.map((picture) => this.pictureOf(picture)),
      turn,
      tint,
    );
  }

  private pictureOf(picture: ModelPicture): Pick<Quad, "tile" | "seamless"> {
    const tileOf = (number: number) => this.index.tiles[number] ?? WHITE;
    if (typeof picture === "number") return { tile: tileOf(picture) };
    const [tile, seamless, rule] = picture;
    const tiles = (this.index.seamless[seamless] ?? []).map(tileOf);
    const joins = this.index.joins[rule];
    return { tile: tileOf(tile), ...(joins && { seamless: { tiles, joins } }) };
  }
}

/** A block's faces, and what they hide of the blocks beside it. */
export class Shape {
  readonly quads: readonly Quad[];
  /** Nothing shows through it or past it. */
  readonly isSolid: boolean;
  private readonly covers: Record<Direction, Cover>;
  private readonly opaqueCovers: Record<Direction, Cover>;

  constructor(quads: readonly Quad[]) {
    this.quads = quads;
    const coversOf = (some: readonly Quad[]) =>
      Object.fromEntries(
        DIRECTIONS.map((side) => [side, new Cover(side, some)]),
      ) as Record<Direction, Cover>;
    this.covers = coversOf(quads);
    this.opaqueCovers = coversOf(
      quads.filter(({ tile }) => tile[3] === OPAQUE),
    );
    this.isSolid = DIRECTIONS.every((side) => this.closes(side));
  }

  /** Whether nothing shows past this side of the block. */
  closes(side: Direction): boolean {
    return this.opaqueCovers[side].isWhole;
  }

  /**
   * Whether it hides a face of the block beside it. Two of the same block, such
   * as glass, hide the faces between them even though they're see through.
   */
  hides(quad: Quad, isSameBlock: boolean): boolean {
    if (!quad.hiddenFrom) return false;
    const side = opposite(quad.hiddenFrom);
    return (isSameBlock ? this.covers : this.opaqueCovers)[side].hides(quad);
  }

  /** Whether it hides a face of the liquid in its own space. */
  hidesLiquid(quad: Quad): boolean {
    return this.opaqueCovers[quad.direction].hides(quad);
  }
}

/** Whether a face lies in the plane of the block's side that it faces. */
export function isFlush({ direction, corners }: Quad): boolean {
  const { x, y, z } = sideOf(direction);
  const end = x + y + z > 0 ? 1 : 0;
  const axis = x ? 0 : y ? 1 : 2;
  return corners.every((corner) => Math.abs((corner[axis] ?? 0) - end) < 1e-3);
}

/** Where a point is across a side of a block, the same from either side of it. */
export function across(side: Direction, [x, y, z]: Point): [number, number] {
  const toward = sideOf(side);
  return toward.x ? [z, y] : toward.y ? [x, z] : [x, y];
}

const CELLS = 16;
type Area = { left: number; right: number; low: number; high: number };

/** Which parts of one side of a block are covered, as 16 rows of 16 bits. */
class Cover {
  readonly isWhole: boolean;
  private readonly rows = new Uint16Array(CELLS);

  constructor(side: Direction, quads: readonly Quad[]) {
    for (const quad of quads) {
      if (quad.direction !== side || !isFlush(quad)) continue;
      const { left, right, low, high } = areaOf(quad);
      for (let row = low; row < high; row++) {
        this.rows[row] = (this.rows[row] ?? 0) | bitsFrom(left, right);
      }
    }
    this.isWhole = this.rows.every((bits) => bits === 0xffff);
  }

  hides(quad: Quad): boolean {
    return this.isWhole || (isFlush(quad) && this.holds(areaOf(quad)));
  }

  private holds({ left, right, low, high }: Area): boolean {
    const bits = bitsFrom(left, right);
    const isArea = bits > 0 && high > low;
    const rows = this.rows.subarray(low, high);
    return isArea && rows.every((covered) => (bits & ~covered) === 0);
  }
}

/** The part of a side that a face covers, to the nearest sixteenth. */
function areaOf({ direction, corners }: Quad): Area {
  const points = corners.map((corner) => across(direction, corner));
  const inCells = (ends: number[]) =>
    ends.map((end) => Math.round(Math.min(Math.max(end, 0), 1) * CELLS));
  const along = inCells(points.map(([end]) => end));
  const up = inCells(points.map(([, end]) => end));
  return {
    left: Math.min(...along),
    right: Math.max(...along),
    low: Math.min(...up),
    high: Math.max(...up),
  };
}

function bitsFrom(start: number, end: number): number {
  return end > start ? ((1 << end) - 1) & ~((1 << start) - 1) : 0;
}

/** Without a picture, it's for a block that only a mod's code can draw. */
function plainCube(color: Point, picture = WHITE): Quad[] {
  const cube = quadsOf([plainBox(...WHOLE_BLOCK)], [picture]);
  return cube.map((quad) => ({ ...quad, color }));
}

/** A number from 0 to 1 that is always the same for the same place. */
function chanceAt({ x, y, z }: Position): number {
  let hash =
    Math.imul(x, 3129871) ^ Math.imul(z, 116129781) ^ Math.imul(y, 668265263);
  hash = Math.imul(hash ^ (hash >>> 15), 2246822519);
  hash = Math.imul(hash ^ (hash >>> 13), 3266489917);
  return ((hash ^ (hash >>> 16)) >>> 0) / 2 ** 32;
}
