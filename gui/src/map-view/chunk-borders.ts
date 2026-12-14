import { Group } from "three";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import type { Position } from "../world.ts";
import { ORDER } from "./draw-order.ts";

const BLOCKS_WIDE = 16;
/** How many chunks have borders on each side of the one in the middle. */
const CHUNKS_AROUND = 3;
/** How far up and down the corners of that one go from where the view looks. */
const BLOCKS_HIGH = 24;

// The game draws the chunk that the player is in and its neighbors this way.
const LOOKS = { middle: "#ffff00", others: "#ff3f3f" };
/** Behind blocks, the borders show only this much. */
const SHOWING_THROUGH = 0.25;

export type Chunk = { x: number; z: number };

/** The chunk that a place is in, as F3 counts them. */
export function chunkOf({ x, z }: Pick<Position, "x" | "z">): Chunk {
  return { x: Math.floor(x / BLOCKS_WIDE), z: Math.floor(z / BLOCKS_WIDE) };
}

/** Both ends of each line, as three numbers for each end. */
type Ends = number[];

/** The lines between a chunk and so many around it, all at one height. */
export function gridAround({ x, z }: Chunk, around: number, y: number): Ends {
  const [west, east] = [edgeOf(x - around), edgeOf(x + around + 1)];
  const [north, south] = [edgeOf(z - around), edgeOf(z + around + 1)];
  return Array.from({ length: 2 * around + 2 }, (_, i) => {
    const [across, down] = [west + i * BLOCKS_WIDE, north + i * BLOCKS_WIDE];
    return [
      ...[across, y, north, across, y, south],
      ...[west, y, down, east, y, down],
    ];
  }).flat();
}

/** The lines up and down at the corners of a chunk. */
export function cornersOf({ x, z }: Chunk, low: number, high: number): Ends {
  const edges = (chunk: number) => [chunk, chunk + 1].map(edgeOf);
  return edges(x).flatMap((x) =>
    edges(z).flatMap((z) => [x, low, z, x, high, z]),
  );
}

/** Where a chunk starts, since a block's middle is at its place. */
function edgeOf(chunk: number): number {
  return chunk * BLOCKS_WIDE - 0.5;
}

/** Lines between the chunks around a place, as F3 and G show them in the game. */
export class ChunkBorders {
  readonly object = new Group();
  private readonly middle = linesIn(LOOKS.middle, ORDER.middleChunk);
  private readonly others = linesIn(LOOKS.others, ORDER.outlines);
  private shown = "";

  constructor() {
    this.object.visible = false;
    this.object.add(...this.others, ...this.middle);
  }

  get areShown(): boolean {
    return this.object.visible;
  }

  toggle(): void {
    this.object.visible = !this.object.visible;
  }

  around(place: Position): void {
    if (!this.areShown) return;
    const chunk = chunkOf(place);
    const floor = Math.round(place.y) - 0.5;
    const wanted = `${chunk.x} ${floor} ${chunk.z}`;
    if (wanted === this.shown) return;
    this.shown = wanted;
    const corners = cornersOf(chunk, floor - BLOCKS_HIGH, floor + BLOCKS_HIGH);
    draw(this.middle, [...gridAround(chunk, 0, floor), ...corners]);
    draw(this.others, gridAround(chunk, CHUNKS_AROUND, floor));
  }
}

/** The same lines twice, where one pair shows faintly through blocks. */
function linesIn(color: string, order: number): LineSegments2[] {
  return [SHOWING_THROUGH, 1].map((opacity) => {
    const material = new LineMaterial({
      color,
      linewidth: 2,
      opacity,
      transparent: true,
      depthWrite: false,
      depthTest: opacity === 1,
    });
    const lines = new LineSegments2(new LineSegmentsGeometry(), material);
    lines.renderOrder = order;
    lines.frustumCulled = false; // their place changes all the time
    return lines;
  });
}

function draw(lines: readonly LineSegments2[], ends: Ends): void {
  for (const line of lines) {
    line.geometry.dispose();
    line.geometry = new LineSegmentsGeometry().setPositions(ends);
  }
}
