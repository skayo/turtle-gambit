import { type Frustum, Group, type Vector3 } from "three";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import { heightOf, nameOf, statusOf } from "../words.ts";
import type { Position } from "../world.ts";
import type { Light } from "./seen-light.ts";
import type { SheetPictures } from "./sheet-picture.ts";
import { TurtleFigure } from "./turtle-figure.ts";
import { TurtleTag } from "./turtle-tag.ts";
import type { Box, Viewpoint } from "./viewpoint.ts";

const EASY_TO_HIT_PX = 24;

export type ShownTurtle = { id: number; figure: TurtleFigure; tag: TurtleTag };

/** Every turtle on the map, each with its name. */
export class ShownTurtles {
  readonly object = new Group();
  readonly names = document.createElement("div");

  private readonly textures: Textures;
  private readonly pictures: SheetPictures;
  private readonly onOpen: (id: number) => void;
  private readonly onGoBack: () => void;
  private readonly shown = new Map<number, ShownTurtle>();

  constructor(
    textures: Textures,
    pictures: SheetPictures,
    onOpen: (id: number) => void,
    onGoBack: () => void,
  ) {
    this.textures = textures;
    this.pictures = pictures;
    this.onOpen = onOpen;
    this.onGoBack = onGoBack;
  }

  get(id: number): ShownTurtle | undefined {
    return this.shown.get(id);
  }

  show(turtle: Turtle, now: number): ShownTurtle {
    const shown = this.shown.get(turtle.id) ?? this.add(turtle.id);
    shown.figure.moveTo(turtle, now);
    const status = statusOf(turtle, new Date());
    shown.tag.show(nameOf(turtle), heightOf(turtle), status);
    return shown;
  }

  /** Returns those that are still on their way. */
  advance(now: number): readonly ShownTurtle[] {
    return this.all.filter(({ figure }) => figure.advance(now));
  }

  /** Lights each one like the blocks around it. */
  takeLight(lightAt: (place: Position) => Light): void {
    for (const { figure } of this.all) figure.takeLight(lightAt);
  }

  /** Has only those glow that the view can't see. */
  glowUnless(canSee: (place: Vector3) => boolean): void {
    for (const { figure } of this.all) {
      figure.glow(!canSee(figure.object.position));
    }
  }

  /**
   * Puts each name over its turtle, or beside what's there already. Out of sight,
   * only the turtle that's followed has one. Following another turtle moves no
   * name, unless there would be no room left for that one's.
   */
  placeNames(view: Viewpoint, followed: ShownTurtle, corner: Box): void {
    const others = this.all.filter((turtle) => turtle !== followed);
    const { position } = followed.figure.object;
    const isInSight = view.isInSight(view.toScreen(position));
    const placeInTurn = (turtles: readonly ShownTurtle[]) => {
      const taken = [corner];
      for (const turtle of turtles) {
        const { position } = turtle.figure.object;
        const waitsAtEdge = turtle === followed;
        const box = turtle.tag.place(position, view, waitsAtEdge, taken);
        if (box) taken.push(box);
        if (box && waitsAtEdge) lowest = box.bottom;
      }
    };
    let lowest = 0;
    placeInTurn(isInSight ? this.all : [...others, followed]);
    const isOutside = lowest > view.window.height;
    if (isOutside) placeInTurn([followed, ...others]);
  }

  /** The turtle at a place in the window, or close enough to be meant. */
  at(x: number, y: number, view: Viewpoint): ShownTurtle | undefined {
    const hits = this.all.flatMap((turtle) => {
      const { position } = turtle.figure.object;
      const at = view.toScreen(position);
      const off = Math.hypot(x - at.x, y - at.y);
      const halfBlock = view.pixelsPerBlockAt(position) / 2;
      const isHit = off < Math.max(halfBlock, EASY_TO_HIT_PX);
      if (!isHit || !view.isInWindow(at)) return [];
      return [{ turtle, miss: Math.max(off - halfBlock, 0), depth: at.z }];
    });
    hits.sort((a, b) => a.miss - b.miss || a.depth - b.depth);
    return hits[0]?.turtle;
  }

  /** The animations on what they carry, as far as they're in view. */
  movingIn(view: Frustum): readonly number[] {
    return this.all.flatMap(({ figure }) => figure.movingIn(view));
  }

  private get all(): readonly ShownTurtle[] {
    return [...this.shown.values()];
  }

  private add(id: number): ShownTurtle {
    const figure = new TurtleFigure(this.textures, this.pictures);
    const tag = new TurtleTag(
      () => this.onOpen(id),
      () => this.onGoBack(),
    );
    this.object.add(figure.object);
    this.names.append(tag.element);
    const turtle = { id, figure, tag };
    this.shown.set(id, turtle);
    return turtle;
  }
}
