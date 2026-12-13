import { MathUtils, Vector3 } from "three";
import type { Status } from "../words.ts";
import type { Size, Viewpoint } from "./viewpoint.ts";

const OVER_TURTLE = new Vector3(0, 0.8, 0);
const FROM_EDGE_PX = 8;

type Side = "left" | "right" | "up" | "down";

/**
 * A turtle's name, which opens its screen, and its status unless it's at work.
 * It's over the turtle, or at the edge of the view while the turtle is out of
 * sight, where it leads back to it.
 */
export class TurtleTag {
  readonly element = document.createElement("button");

  private readonly nameLine = document.createElement("span");
  private readonly statusLine = document.createElement("span");
  private isOpen = false;
  private side: Side | undefined;

  constructor(onOpen: () => void, onGoBack: () => void) {
    this.element.type = "button";
    this.element.className = "turtle-tag";
    this.element.hidden = true;
    const lines = document.createElement("span");
    lines.append(this.nameLine, this.statusLine);
    this.element.append(lines);
    this.element.addEventListener("click", () => {
      if (this.side) onGoBack();
      else onOpen();
    });
  }

  get name(): string {
    return this.nameLine.textContent ?? "";
  }

  show(name: string, { brief, isTrouble }: Status): void {
    this.nameLine.textContent = name;
    this.statusLine.textContent = brief;
    this.statusLine.className = isTrouble ? "status trouble" : "status";
    this.element.hidden = false;
    this.describe();
  }

  markOpen(isOpen: boolean): void {
    this.isOpen = isOpen;
    this.describe();
  }

  place(turtle: Vector3, view: Viewpoint): void {
    const at = view.toScreen(turtle);
    const edge = view.isInSight(at) ? undefined : edgeToward(at, view.clear);
    if (edge?.side !== this.side) {
      this.side = edge?.side;
      this.describe();
    }

    const { offsetWidth: width, offsetHeight: height } = this.element;
    const over = view.toScreen(turtle.clone().add(OVER_TURTLE));
    const spot = edge ?? { x: over.x, y: over.y - height / 2 };
    const area = edge ? view.clear : view.window;
    const margin = edge ? FROM_EDGE_PX : 0;
    const keptIn = (middle: number, size: number, end: number) =>
      MathUtils.clamp(middle - size / 2, margin, end - size - margin);
    const left = Math.round(keptIn(spot.x, width, area.width));
    const top = Math.round(keptIn(spot.y, height, area.height));
    this.element.style.translate = `${left}px ${top}px`;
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
 * The spot on an area's edge in the direction of something out of sight, going
 * out from the middle. Its z is over 1 if it's behind the camera.
 */
export function edgeToward(
  at: { x: number; y: number; z: number },
  { width, height }: Size,
): { x: number; y: number; side: Side } {
  const middle = { x: width / 2, y: height / 2 };
  // Behind the camera, left trades places with right, and up with down.
  const way = at.z > 1 ? -1 : 1;
  const x = (at.x - middle.x) * way;
  const y = (at.y - middle.y) * way;
  const isStraightBehind = x === 0 && y === 0;
  if (isStraightBehind) return { x: middle.x, y: height, side: "down" };

  const toSide = middle.x / Math.abs(x);
  const toTopOrBottom = middle.y / Math.abs(y);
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
