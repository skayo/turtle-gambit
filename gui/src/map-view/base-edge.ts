import { Group } from "three";
import type { Position } from "../world.ts";
import { draw, type Ends, linesIn } from "./border-lines.ts";
import { ORDER } from "./draw-order.ts";

/** The lowest x and z, and the highest. */
export type Area = readonly [
  west: number,
  north: number,
  east: number,
  south: number,
];

const COLOR = "#ff55ff";
const LINE_PX = 3;
const BETWEEN_POSTS = 16;
/** How far its rails are from the height that the view looks at. */
const RAILS = [-8, 0, 8, 16];

/** The lines of a fence around the outer sides of an area's blocks. */
export function fenceAround(area: Area, rails: readonly number[]): Ends {
  const [west, north] = [area[0] - 0.5, area[1] - 0.5];
  const [east, south] = [area[2] + 0.5, area[3] + 0.5];
  const [low, high] = [Math.min(...rails), Math.max(...rails)];
  const post = (x: number, z: number) => [x, low, z, x, high, z];
  return [
    ...rails.flatMap((y) => [
      ...[west, y, north, east, y, north],
      ...[west, y, south, east, y, south],
      ...[west, y, north, west, y, south],
      ...[east, y, north, east, y, south],
    ]),
    ...placesBetween(west, east).flatMap((x) => [
      ...post(x, north),
      ...post(x, south),
    ]),
    ...placesBetween(north, south)
      .slice(1, -1)
      .flatMap((z) => [...post(west, z), ...post(east, z)]),
  ];
}

/** Where the posts stand on a side, with one at each end. */
function placesBetween(start: number, end: number): number[] {
  const count = Math.ceil((end - start) / BETWEEN_POSTS);
  const places = Array.from({ length: count }, (_, i) => {
    return start + i * BETWEEN_POSTS;
  });
  return [...places, end];
}

/** A fence around what the whole base is meant to stay between. */
export class BaseEdge {
  readonly object = new Group();
  private readonly lines = linesIn(COLOR, ORDER.baseEdge, LINE_PX);
  private area: Area | undefined;

  constructor() {
    this.object.visible = false;
    this.object.add(...this.lines);
  }

  get isKnown(): boolean {
    return this.area !== undefined;
  }

  get isShown(): boolean {
    return this.object.visible;
  }

  /** Hides it if there's none. */
  goAround(area: Area | undefined): void {
    this.area = area;
    if (area) draw(this.lines, fenceAround(area, RAILS));
    else this.object.visible = false;
  }

  toggle(): void {
    this.object.visible = this.isKnown && !this.object.visible;
  }

  /** Has it stand at the height of a place. */
  standAt({ y }: Position): void {
    this.object.position.y = Math.round(y) - 0.5;
  }
}
