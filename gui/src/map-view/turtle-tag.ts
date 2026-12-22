import { MathUtils, Vector3 } from "three";
import type { Status } from "../words.ts";
import type { Box, Viewpoint } from "./viewpoint.ts";

const OVER_TURTLE = new Vector3(0, 0.8, 0);
const FROM_EDGE_PX = 8;
const BETWEEN_NAMES_PX = 8;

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

  /**
   * Returns the box it fills, if it shows, which covers none of those that are
   * taken. Only one that waits at the edge makes way for what covers the map.
   */
  place(
    turtle: Vector3,
    view: Viewpoint,
    waitsAtEdge: boolean,
    taken: readonly Box[],
  ): Box | undefined {
    const at = view.toScreen(turtle);
    const isOver = waitsAtEdge ? view.isInSight(at) : view.isInWindow(at);
    this.element.hidden = !isOver && !waitsAtEdge;
    this.placed = undefined;
    if (this.element.hidden) return undefined;
    const edge = isOver ? undefined : edgeToward(at, view.clear);
    if (edge?.side !== this.side) {
      this.side = edge?.side;
      this.describe();
    }

    const { offsetWidth: width, offsetHeight: height } = this.element;
    const over = view.toScreen(turtle.clone().add(OVER_TURTLE));
    const spot = edge ?? { x: over.x, y: over.y - height / 2 };
    const { width: right, height: bottom } = view.window;
    const area = edge ? view.clear : { left: 0, top: 0, right, bottom };
    const margin = edge ? FROM_EDGE_PX : 0;
    const keptIn = (middle: number, size: number, start: number, end: number) =>
      Math.round(
        MathUtils.clamp(middle - size / 2, start + margin, end - size - margin),
      );
    const left = keptIn(spot.x, width, area.left, area.right);
    const wanted = keptIn(spot.y, height, area.top, area.bottom);
    const boxAt = (top: number) => {
      return { left, top, right: left + width, bottom: top + height };
    };
    const box = boxAt(freeTop(boxAt(wanted), taken, area.top + margin));
    this.element.style.translate = `${box.left}px ${box.top}px`;
    this.placed = box;
    return box;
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
        box.left < wanted.right + BETWEEN_NAMES_PX &&
        wanted.left < box.right + BETWEEN_NAMES_PX &&
        box.top < top + height + BETWEEN_NAMES_PX &&
        top < box.bottom + BETWEEN_NAMES_PX,
    );
  let top = wanted.top;
  for (let box = inTheWay(top); box; box = inTheWay(top)) {
    top = box.top - BETWEEN_NAMES_PX - height;
  }
  if (top >= highest) return top;

  top = wanted.top;
  for (let box = inTheWay(top); box; box = inTheWay(top)) {
    top = box.bottom + BETWEEN_NAMES_PX;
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
