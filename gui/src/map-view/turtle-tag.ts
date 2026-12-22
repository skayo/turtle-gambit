import { MathUtils, Vector3 } from "three";
import type { Status } from "../words.ts";
import type { Home } from "./names-apart.ts";
import type { Box, Size, Viewpoint } from "./viewpoint.ts";

const OVER_TURTLE = new Vector3(0, 0.8, 0);
const FROM_EDGE_PX = 8;
const BETWEEN_PX = 8;
const BEYOND_PX = 100;

type Side = "left" | "right" | "up" | "down";

/**
 * A turtle's name and height, and its status unless it's at work. A click on it
 * opens its screen. It's over the turtle, or at the edge of the view while the
 * turtle is out of sight, where it leads back to it.
 */
export class TurtleTag {
  readonly element = document.createElement("button");

  private readonly nameText = document.createElement("span");
  private readonly heightText = document.createElement("span");
  private readonly statusLine = document.createElement("span");
  private isOpen = false;
  private side: Side | undefined;
  private placed: Box | undefined;

  constructor(onOpen: () => void, onGoBack: () => void) {
    this.element.type = "button";
    this.element.className = "turtle-tag";
    this.element.tabIndex = -1; // the list leads to every turtle by keyboard
    this.nameText.className = "name";
    this.heightText.className = "height";
    const lines = document.createElement("span");
    lines.append(this.nameText, " ", this.heightText, this.statusLine);
    this.element.append(lines);
    this.element.addEventListener("click", () => {
      if (this.side) onGoBack();
      else onOpen();
    });
  }

  get name(): string {
    return this.nameText.textContent ?? "";
  }

  show(name: string, height: string, { brief, isTrouble }: Status): void {
    this.nameText.textContent = name;
    this.heightText.textContent = height;
    this.statusLine.textContent = brief;
    this.statusLine.className = isTrouble ? "status trouble" : "status";
    this.describe();
  }

  markOpen(isOpen: boolean): void {
    this.isOpen = isOpen;
    this.describe();
  }

  /** What it fills of the window, if it's over its turtle. */
  get overTurtle(): Box | undefined {
    return this.side ? undefined : this.placed;
  }

  /** Where it is by itself while its turtle is in the window: beside the corner. */
  homeOver(turtle: Vector3, view: Viewpoint, corner: Box): Home | undefined {
    if (!view.isInWindow(view.toScreen(turtle))) return undefined;
    this.element.hidden = false; // since it has no size while it is
    const { width, height } = this.size;
    const { x, y } = view.toScreen(turtle.clone().add(OVER_TURTLE));
    const { width: right, height: lowest } = view.window;
    const over = {
      left: keptIn(x, width, 0, right),
      top: keptIn(y - height / 2, height, 0, lowest),
    };
    const beside = corner.right + BETWEEN_PX;
    const under = corner.bottom + BETWEEN_PX;
    const { left, top } = outOfCorner(over, beside, under, right - width);
    const highest = left < beside ? under : 0;
    return { box: boxAt(left, top, this.size), highest, lowest };
  }

  /** Shows it over its turtle, or hides it if it has no place there. */
  putOver(box: Box | undefined): void {
    this.element.hidden = !box;
    this.placed = box;
    this.turnToward(undefined);
    if (box) this.moveTo(box);
  }

  /** Shows it at the edge toward its turtle, where it covers none of the others. */
  waitAtEdge(turtle: Vector3, view: Viewpoint, others: readonly Box[]): void {
    this.element.hidden = false;
    this.placed = undefined;
    const { clear } = view;
    const { x, y, side } = edgeToward(view.toScreen(turtle), clear);
    this.turnToward(side);
    const { width, height } = this.size;
    const [highest, lowest] = [
      clear.top + FROM_EDGE_PX,
      clear.bottom - FROM_EDGE_PX,
    ];
    const [start, end] = [
      clear.left + FROM_EDGE_PX,
      clear.right - FROM_EDGE_PX,
    ];
    const left = keptIn(x, width, start, end);
    const wanted = keptIn(y, height, highest, lowest);
    const top = freeTop(boxAt(left, wanted, this.size), others, highest);
    const isOutside = top + height > lowest;
    this.moveTo(boxAt(left, isOutside ? wanted : top, this.size));
  }

  private get size(): Size {
    const { offsetWidth: width, offsetHeight: height } = this.element;
    return { width, height };
  }

  private moveTo({ left, top }: Box): void {
    this.element.style.translate = `${left}px ${top}px`;
  }

  private turnToward(side: Side | undefined): void {
    if (side === this.side) return;
    this.side = side;
    this.describe();
  }

  private describe(): void {
    const { element, name, side } = this;
    element.ariaExpanded = side ? null : String(this.isOpen);
    element.ariaLabel = side ? `Go back to ${name}` : null;
    if (side) {
      element.dataset.toward = side;
      element.dataset.tooltip = `${name}\nClick or press F to go back`;
    } else {
      delete element.dataset.toward;
      delete element.dataset.tooltip;
    }
  }
}

/**
 * Where the top of a box goes so that it covers no other: up as far as it takes,
 * or down if there isn't room above.
 */
export function freeTop(
  wanted: Box,
  taken: readonly Box[],
  highest: number,
): number {
  const height = wanted.bottom - wanted.top;
  const inTheWay = (top: number) =>
    taken.find(
      (box) =>
        box.left < wanted.right + BETWEEN_PX &&
        wanted.left < box.right + BETWEEN_PX &&
        box.top < top + height + BETWEEN_PX &&
        top < box.bottom + BETWEEN_PX,
    );
  let top = wanted.top;
  for (let box = inTheWay(top); box; box = inTheWay(top)) {
    top = box.top - BETWEEN_PX - height;
  }
  if (top >= highest) return top;

  top = wanted.top;
  for (let box = inTheWay(top); box; box = inTheWay(top)) {
    top = box.bottom + BETWEEN_PX;
  }
  return top;
}

/**
 * The spot on an area's edge in the direction of something out of sight, going
 * out from the middle. Its z is over 1 if it's behind the camera.
 */
export function edgeToward(
  at: { x: number; y: number; z: number },
  { left, top, right, bottom }: Box,
): { x: number; y: number; side: Side } {
  const middle = { x: (left + right) / 2, y: (top + bottom) / 2 };
  // Behind the camera, left trades places with right, and up with down.
  const way = at.z > 1 ? -1 : 1;
  const x = (at.x - middle.x) * way;
  const y = (at.y - middle.y) * way;
  const isStraightBehind = x === 0 && y === 0;
  if (isStraightBehind) return { x: middle.x, y: bottom, side: "down" };

  const toSide = (right - middle.x) / Math.abs(x);
  const toTopOrBottom = (bottom - middle.y) / Math.abs(y);
  const far = Math.min(toSide, toTopOrBottom);
  const isBeside = toSide < toTopOrBottom;
  const leftOrRight = x > 0 ? "right" : "left";
  const upOrDown = y > 0 ? "down" : "up";
  return {
    x: middle.x + x * far,
    y: middle.y + y * far,
    side: isBeside ? leftOrRight : upOrDown,
  };
}

/**
 * Moves a name off what fills the upper left corner of the window, straight away
 * from a point beyond that corner. So while its turtle goes under there, it slides
 * along the edge.
 */
export function outOfCorner(
  { left, top }: { left: number; top: number },
  beside: number,
  under: number,
  rightmost: number,
): { left: number; top: number } {
  if (left >= beside || top >= under) return { left, top };
  if (beside > rightmost) return { left, top: under };
  const [across, down] = [left + BEYOND_PX, top + BEYOND_PX];
  const away = Math.min(
    (beside + BEYOND_PX) / across,
    (under + BEYOND_PX) / down,
  );
  return {
    left: Math.round(across * away - BEYOND_PX),
    top: Math.round(down * away - BEYOND_PX),
  };
}

function keptIn(
  middle: number,
  size: number,
  start: number,
  end: number,
): number {
  return Math.round(MathUtils.clamp(middle - size / 2, start, end - size));
}

function boxAt(left: number, top: number, { width, height }: Size): Box {
  return { left, top, right: left + width, bottom: top + height };
}
