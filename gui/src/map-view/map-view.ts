import { type Frustum, Scene, Vector3, WebGLRenderer } from "three";
import { boundsOf } from "../region.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import type { Quad } from "../shape.ts";
import { isPlainPress } from "../shortcuts.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import { NOT_PLACED, NOT_SEEN } from "../words.ts";
import type { Preview, WorkLeft } from "../work-left.ts";
import { keyOf, type Position } from "../world.ts";
import { Backdrop } from "./backdrop.ts";
import { type Area, BaseEdge } from "./base-edge.ts";
import {
  asGlow,
  asSeaEnd,
  asSeen,
  asShadow,
  BlockFaces,
} from "./block-faces.ts";
import { BlockOutline } from "./block-outline.ts";
import { ChunkBorders, chunkOf } from "./chunk-borders.ts";
import { FlightKeys } from "./flight-keys.ts";
import { handOn } from "./hand-on.ts";
import { Mirror } from "./mirror.ts";
import { isMotionReduced } from "./motion.ts";
import { Ripples } from "./ripples.ts";
import { SheetPictures } from "./sheet-picture.ts";
import { type ShownTurtle, ShownTurtles } from "./shown-turtles.ts";
import { ShownWork } from "./shown-work.ts";
import { SoftGlow } from "./soft-glow.ts";
import { SunShadows } from "./sun-shadows.ts";
import { type Box, type Size, Viewpoint } from "./viewpoint.ts";
import { isUnderWater } from "./water.ts";

const DRAG_PX = 4;
const HINT_MS = 3000;
/** Between two frames of a view that moves by itself: 60 of them a second. */
const SMOOTH_MS = 12;
/** The same while only turtles or blocks change: 30 or 40, by the screen. */
const CALM_MS = 24;

const POINTED_AT = "#ffffff";
const SELECTED = "#ffff55";

/** A block that someone picked, or a place where there's none that they know. */
export type Selected = {
  position: Position;
  name: string;
  note: string;
};

/** The same for what's under the pointer, with all its faces. */
type PointedAt = Selected & { whole: readonly Quad[] };

/** The 3D map. It draws only when something in view changes. */
export class MapView {
  private readonly container: HTMLElement;
  private readonly corner: HTMLElement;
  private readonly seen: SeenWorld;
  private readonly textures: Textures;
  private readonly renderer = new WebGLRenderer({
    antialias: true,
    stencil: true, // for the turtles' mark
  });
  private readonly scene = new Scene();
  private readonly view: Viewpoint;
  private readonly keys: FlightKeys;
  private readonly backdrop: Backdrop;
  private readonly pictures: SheetPictures;
  private readonly faces: BlockFaces;
  private readonly shadows = new SunShadows();
  private readonly mirror = new Mirror();
  private readonly ripples = new Ripples();
  private readonly glow = new SoftGlow();
  private readonly work: ShownWork;
  private readonly outline = new BlockOutline(POINTED_AT);
  private readonly selectedOutline = new BlockOutline(SELECTED);
  private readonly onSelect: (selected: Selected | undefined) => void;
  private readonly onGoBack: (id: number) => void;
  private readonly onBorders: (areShown: boolean) => void;
  private readonly onEdge: (
    edge: Pick<BaseEdge, "isKnown" | "isShown">,
  ) => void;
  private readonly borders = new ChunkBorders();
  private readonly edge = new BaseEdge();
  private readonly turtles: ShownTurtles;
  private readonly hint = document.createElement("p");
  private readonly label = document.createElement("div");
  private readonly blockName = document.createElement("span");
  private readonly blockPlace = document.createElement("span");
  private pointer: { x: number; y: number } | undefined;
  /** Where blocks show turtles that nothing else was heard of yet. */
  private strangers: Position[] = [];
  private followed: ShownTurtle | undefined;
  private selected: PointedAt | undefined;
  private isScreenOpen = false;
  private frameRequested = false;
  private nextFrame: number | undefined;
  private nextFrameAt = Infinity;
  private drawnAt = 0;

  /**
   * The corner is a part of the page over the map, which no name goes under. On
   * `onGoBack`, somebody wants to go back to the turtle that the view followed.
   */
  constructor(
    container: HTMLElement,
    corner: HTMLElement,
    seen: SeenWorld,
    textures: Textures,
    onOpen: (id: number) => void,
    onSelect: (selected: Selected | undefined) => void,
    onGoBack: (id: number) => void,
    onBorders: (areShown: boolean) => void,
    onEdge: (edge: Pick<BaseEdge, "isKnown" | "isShown">) => void,
  ) {
    this.onSelect = onSelect;
    this.onGoBack = onGoBack;
    this.onBorders = onBorders;
    this.onEdge = onEdge;
    this.container = container;
    this.corner = corner;
    this.seen = seen;
    this.textures = textures;
    this.pictures = new SheetPictures(textures.blockSheet, textures.animations);
    const { pictures } = this;
    const outdoors = {
      ...this.shadows.uniforms,
      ...this.mirror.uniforms,
      ...this.ripples.uniforms,
    };
    this.backdrop = new Backdrop(textures.sky, pictures, outdoors);
    const blocks = { blockAt: (position: Position) => this.blockAt(position) };
    const passes = [
      asSeen(pictures, outdoors),
      asSeaEnd(),
      asShadow(pictures),
      asGlow(pictures),
    ];
    this.faces = new BlockFaces(blocks, textures.shapes, passes);
    this.work = new ShownWork(textures.shapes, this.pictures);
    this.turtles = new ShownTurtles(textures, this.pictures, onOpen, () =>
      this.goBack(),
    );
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.scene.add(
      this.backdrop.object,
      this.faces.object,
      this.glow.object,
      this.work.object,
      this.outline.object,
      this.selectedOutline.object,
      this.borders.object,
      this.edge.object,
      this.turtles.object,
    );

    this.hint.className = "hint";
    this.hint.role = "status";
    this.label.className = "block-label";
    this.label.hidden = true;
    this.blockName.className = "name";
    this.blockPlace.className = "place";
    this.label.append(this.blockName, " ", this.blockPlace);
    container.append(
      this.renderer.domElement,
      this.turtles.names,
      this.hint,
      this.label,
    );

    this.view = new Viewpoint(
      this.renderer.domElement,
      () => this.requestFrame(),
      () => this.tellWayBack(),
      (eye, place) => this.faces.canSee(eye, place),
    );
    this.keys = new FlightKeys(document, () => this.requestFrame());
    this.listenForClicks(onOpen);
    this.listenForPointing();
    this.listenForKeys();

    new ResizeObserver(() => this.fit()).observe(container);
  }

  blockChanged(position: Position): void {
    if (idOfTurtle(this.blockAt(position)) !== undefined) {
      this.strangers.push(position);
    }
    this.faces.changed(position);
    this.work.changed(position);
    this.view.include(position);
    this.drawAgainIn(CALM_MS);
  }

  /** Shows this work ahead, in place of what there was. */
  showWork(all: readonly WorkLeft[]): void {
    this.work.show(all);
    const regions = all.flatMap(({ preview: { areas, sites } }) => [
      ...areas,
      ...sites,
    ]);
    this.view.includeWork(regions.flatMap(({ low, high }) => [low, high]));
    this.requestFrame();
  }

  /** Brings a place to the middle and stays there, from up close. */
  goToPlace({ x, y, z }: Position): void {
    this.view.stopAt(new Vector3(x, y, z), performance.now());
    this.requestFrame();
  }

  /** Selects what's under the pointer, unless something is selected already. */
  selectSomething(): boolean {
    if (!this.selected && this.pointer) {
      this.select(this.pointedAt(this.pointer));
    }
    if (!this.selected) this.say("Point at a block to ask for something there");
    return this.selected !== undefined;
  }

  deselect(): void {
    this.select(undefined);
  }

  get window(): Size {
    return this.view.window;
  }

  /** The roomiest part of the map that no screen covers. */
  get clear(): Box {
    return this.view.clear;
  }

  /** What the turtle that's followed fills of the window, and its name too. */
  get followedInWindow(): readonly Box[] {
    if (!this.followed) return [];
    const { figure, tag } = this.followed;
    const name = tag.overTurtle;
    return [
      this.view.boxAround(figure.object.position),
      ...(name ? [name] : []),
    ];
  }

  /** Goes to where all of a job or a goal is in view. */
  goToWork({ areas, sites }: Preview): void {
    const bounds = boundsOf([...areas, ...sites]);
    if (!bounds) return;
    const [low, high] = [bounds.low, bounds.high].map(
      ({ x, y, z }) => new Vector3(x, y, z),
    ) as [Vector3, Vector3];
    this.view.showAll(low, high, performance.now());
    this.requestFrame();
  }

  turtleChanged(turtle: Turtle): void {
    const isNew = !this.turtles.get(turtle.id);
    const shown = this.turtles.show(turtle, performance.now());
    if (isNew) this.takeAway(turtle.id);
    this.view.include(turtle.position);
    if (!this.followed) {
      this.turnTo(shown);
      this.view.startAt(shown.figure.object.position);
    }
    this.drawAgainIn(CALM_MS);
  }

  /** The turtle that the view follows, or followed before it was moved away. */
  get followedId(): number | undefined {
    return this.followed?.id;
  }

  /** Whether the view went to a turtle, and follows it since. */
  isAt(id: number): boolean {
    return id === this.followedId && this.view.isAtTurtle;
  }

  /** Whether the view is still going to the turtle that it follows. */
  get isOnItsWay(): boolean {
    return this.view.isFollowing && this.view.isOnItsWay;
  }

  /** Follows a turtle from now on, from where it is in the window. */
  follow(id: number): void {
    const turtle = this.turtles.get(id);
    const isFollowed = id === this.followedId && this.view.isFollowing;
    if (!turtle || isFollowed) return;
    this.turnTo(turtle);
    this.view.follow(turtle.figure.object.position);
  }

  /** Follows a turtle from now on, from up close. */
  goTo(id: number): void {
    const turtle = this.turtles.get(id);
    if (!turtle) return;
    this.turnTo(turtle);
    this.view.goTo(turtle.figure.object.position, performance.now());
  }

  /** Has what the map says, and where it goes next, beside what covers it. */
  keepClear(cover: Box | undefined): void {
    this.view.keepClear(cover);
    this.placeHint();
    this.requestFrame();
  }

  /** Says whether the screen of the turtle that's followed is open. */
  markOpen(isOpen: boolean): void {
    this.isScreenOpen = isOpen;
    this.followed?.tag.markOpen(isOpen);
    this.requestFrame();
  }

  private turnTo(turtle: ShownTurtle): void {
    this.followed?.tag.markOpen(false);
    this.followed = turtle;
    turtle.tag.markOpen(this.isScreenOpen);
    this.requestFrame();
  }

  private goBack(): void {
    if (this.followed) this.onGoBack(this.followed.id);
  }

  private tellWayBack(): void {
    this.say(`Press F to go back to ${this.followed?.tag.name}`);
  }

  private select(selected: PointedAt | undefined): void {
    this.selected = selected;
    if (selected) {
      this.selectedOutline.around(selected.position, selected.whole);
    } else this.selectedOutline.hide();
    this.onSelect(selected);
    this.requestFrame();
  }

  /** Shows a few words over the bottom of the map for a moment. */
  say(words: string): void {
    this.hint.textContent = words;
    this.hint.animate({ opacity: [1, 1, 0], offset: [0, 0.7, 1] }, HINT_MS);
  }

  toggleBorders(): void {
    this.borders.toggle();
    this.onBorders(this.borders.areShown);
    this.say(`Chunk borders: ${this.borders.areShown ? "shown" : "hidden"}`);
    this.requestFrame();
  }

  /** What the whole base is meant to stay between, if anything. */
  showBase(area: Area | undefined): void {
    this.edge.goAround(area);
    this.onEdge(this.edge);
    this.requestFrame();
  }

  toggleEdge(): void {
    if (!this.edge.isKnown) {
      this.say("Nobody has written down where the base ends");
      return;
    }
    this.edge.toggle();
    this.onEdge(this.edge);
    this.say(`Edge of the base: ${this.edge.isShown ? "shown" : "hidden"}`);
    this.requestFrame();
  }

  private async copyPlace(): Promise<void> {
    const pointedAt = this.pointer && this.pointedAt(this.pointer);
    if (!pointedAt) return this.say("Point at a block to copy its coordinates");
    const place = written(pointedAt.position);
    try {
      await navigator.clipboard.writeText(place);
      this.say(`Copied ${place}`);
    } catch {
      this.say(`The browser didn't let the page copy ${place}`);
    }
  }

  private listenForClicks(onOpen: (id: number) => void): void {
    const canvas = this.renderer.domElement;
    const { names } = this.turtles;
    const pressed = { x: 0, y: 0 };
    let pressedName: HTMLElement | null | undefined;
    let isDrag = false;
    let startedOnTurtle = false;
    let selectedBefore: PointedAt | undefined;
    canvas.addEventListener("pointerdown", ({ offsetX, offsetY }) => {
      pressed.x = offsetX;
      pressed.y = offsetY;
      pressedName = undefined;
      isDrag = false;
    });
    handOn(["pointerdown", "wheel", "contextmenu"], names, canvas);
    // From then on the canvas has the pointer, so it gets the click on a name too.
    names.addEventListener("pointerdown", ({ target }) => {
      pressedName = (target as HTMLElement).closest("button");
    });
    canvas.addEventListener("pointermove", ({ offsetX, offsetY, buttons }) => {
      if (buttons === 0) {
        const turtle = this.turtles.at(offsetX, offsetY, this.view);
        canvas.style.cursor = turtle ? "pointer" : "";
      } else if (
        Math.hypot(offsetX - pressed.x, offsetY - pressed.y) > DRAG_PX
      ) {
        isDrag = true;
      }
    });
    canvas.addEventListener("click", ({ offsetX, offsetY, detail }) => {
      const turtle = this.turtles.at(offsetX, offsetY, this.view);
      if (detail === 1) startedOnTurtle = !!turtle || !!pressedName;
      if (isDrag) return;
      if (pressedName) return pressedName.click();
      if (turtle) return onOpen(turtle.id);
      if (detail !== 1) return;
      selectedBefore = this.selected;
      this.select(this.pointedAt({ x: offsetX, y: offsetY }));
    });
    canvas.addEventListener("dblclick", ({ offsetX, offsetY }) => {
      if (startedOnTurtle) return; // its screen took both clicks
      this.select(selectedBefore); // it was only a part of the double click
      const pointedAt = this.pointedAt({ x: offsetX, y: offsetY });
      if (pointedAt) this.goToPlace(pointedAt.position);
    });
  }

  private listenForPointing(): void {
    const canvas = this.renderer.domElement;
    canvas.addEventListener("pointermove", ({ offsetX, offsetY, buttons }) => {
      const isDrag = buttons !== 0;
      this.pointer = isDrag ? undefined : { x: offsetX, y: offsetY };
      this.requestFrame();
    });
    canvas.addEventListener("pointerleave", () => {
      this.pointer = undefined;
      this.requestFrame();
    });
  }

  private listenForKeys(): void {
    document.addEventListener("keydown", (event) => {
      if (!isPlainPress(event)) return;
      const key = event.key.toLowerCase();
      if (key === "f") this.goBack();
      if (key === "g") this.toggleBorders();
      if (key === "b") this.toggleEdge();
      if (key === "c") this.copyPlace();
    });
  }

  /** What's seen at a place, apart from turtles that show where they are now. */
  private blockAt(position: Position): Sight {
    const sight = this.seen.blockAt(position);
    const id = idOfTurtle(sight);
    return id !== undefined && this.turtles.get(id) ? null : sight;
  }

  /** Has a turtle's blocks go, now that its figure shows where it is. */
  private takeAway(id: number): void {
    const isIt = (position: Position) =>
      idOfTurtle(this.seen.blockAt(position)) === id;
    for (const position of this.strangers.filter(isIt)) {
      this.faces.changed(position);
    }
    this.strangers = this.strangers.filter((position) => !isIt(position));
  }

  private fit(): void {
    const { clientWidth: width, clientHeight: height } = this.container;
    this.renderer.setSize(width, height);
    this.view.fit({ width, height });
    this.placeHint();
    this.draw();
  }

  private placeHint(): void {
    const { left, right, bottom } = this.clear;
    this.hint.style.left = `${(left + right) / 2}px`;
    this.hint.style.top = `${bottom}px`;
    this.hint.style.maxWidth = `${right - left}px`;
  }

  private requestFrame(): void {
    if (this.frameRequested) return;
    this.frameRequested = true;
    requestAnimationFrame(() => {
      this.frameRequested = false;
      this.draw();
    });
  }

  /**
   * Draws again this long after the last time, for what moves by itself. At the
   * full speed of the screen, turtles at work would soon empty a battery.
   */
  private drawAgainIn(ms: number): void {
    const at = this.drawnAt + ms;
    if (at >= this.nextFrameAt) return;
    clearTimeout(this.nextFrame);
    this.nextFrameAt = at;
    const wait = Math.max(at - performance.now(), 0);
    this.nextFrame = window.setTimeout(() => this.requestFrame(), wait);
  }

  private draw(): void {
    const now = performance.now();
    this.drawnAt = now;
    clearTimeout(this.nextFrame);
    this.nextFrameAt = Infinity;
    const { view, turtles, followed } = this;
    const { camera } = view;
    const moving = turtles.advance(now);
    const flight = this.keys.take(now);
    let isViewMoving = false;
    if (followed) {
      view.fly(flight);
      const { position } = followed.figure.object;
      isViewMoving = view.advance(position, now);
      const corner = this.corner.getBoundingClientRect();
      turtles.placeNames(view, followed, corner);
    }
    turtles.glowUnless((place) => this.faces.canSee(camera.position, place));
    const shownAt = isMotionReduced() ? 0 : now;
    const { shapes } = this.textures;
    const isInWater = isUnderWater(camera.position, this.seen, shapes);
    this.backdrop.surround(camera.position, shownAt, view.reach, isInWater);
    this.faces.refresh(camera.position);
    if (this.faces.isBehind) this.requestFrame();
    turtles.takeLight((place) => this.faces.lightAt(place));
    this.work.refresh();
    this.borders.around(view.middle);
    this.edge.standAt(view.middle);
    this.nameWhatIsPointedAt();
    this.pictures.showAt(shownAt);
    this.drawShadows();
    this.drawGlow();
    this.drawWater(shownAt);
    this.renderer.render(this.scene, camera);
    const { inView } = view;
    const isTurtleMoving = moving.some(
      (turtle) => turtle === followed || turtle.figure.isNear(inView),
    );
    if (this.keys.areHeld) this.requestFrame();
    else if (isViewMoving) this.drawAgainIn(SMOOTH_MS);
    else if (isTurtleMoving) this.drawAgainIn(CALM_MS);
    else this.keepPicturesMoving(inView, now);
  }

  private drawShadows(): void {
    const { renderer, faces, view } = this;
    this.shadows.refresh(
      renderer,
      faces.object,
      view.camera.position,
      view.middle,
      faces.changesOutdoors,
    );
  }

  private drawGlow(): void {
    const { renderer, faces } = this;
    const { camera, inView } = this.view;
    const isAny = faces.hasGlowIn(inView);
    this.glow.refresh(renderer, faces.object, camera, isAny);
  }

  private drawWater(now: number): void {
    this.ripples.moveTo(now);
    this.mirror.refresh(this.renderer, this.scene, this.view.camera);
  }

  /** Draws again once a picture in view changes, and never if none does. */
  private keepPicturesMoving(view: Frustum, now: number): void {
    if (isMotionReduced()) return;
    const moving = [
      ...this.faces.movingIn(view),
      ...this.work.movingIn(view),
      ...this.turtles.movingIn(view),
    ];
    const wait = this.pictures.untilChange(moving, now);
    this.drawAgainIn(wait);
  }

  /** What's at a place in the window, unless that's a turtle. */
  private pointedAt(at: { x: number; y: number }): PointedAt | undefined {
    const { view, textures } = this;
    if (this.turtles.at(at.x, at.y, view)) return undefined;
    const [eye, toward] = [view.camera.position, view.toward(at)];
    const position = this.faces.pointedAt(eye, toward);
    const planned = this.work.pointedAt(eye, toward);
    const distanceTo = (place: Position) => eye.distanceToSquared(place);
    const isPlannedNearer =
      planned &&
      (!position || distanceTo(planned.position) <= distanceTo(position));
    if (isPlannedNearer) {
      const { block, ...found } = planned;
      return { ...found, name: textures.nameOf(block.name), note: NOT_PLACED };
    }
    if (!position) return undefined;
    const block = this.seen.blockAt(position);
    const name = block ? textures.nameOf(block.name) : NOT_SEEN;
    const note = block ? textures.nameOfPlantIn(block) : "";
    return { position, name, note, whole: this.faces.wholeAt(position) };
  }

  private nameWhatIsPointedAt(): void {
    const { pointer } = this;
    const pointedAt = pointer && this.pointedAt(pointer);
    const { selected } = this;
    const isSelected =
      pointedAt &&
      selected &&
      keyOf(pointedAt.position) === keyOf(selected.position);
    if (pointedAt && !isSelected) {
      this.outline.around(pointedAt.position, pointedAt.whole);
    } else this.outline.hide();

    this.label.hidden = !pointedAt;
    if (!pointedAt || !pointer) return;
    const { position, name, note } = pointedAt;
    this.blockName.textContent = name;
    const { x, z } = chunkOf(position);
    const chunk = this.borders.areShown && `Chunk ${x} ${z}`;
    const lines = [written(position), chunk, note].filter(Boolean);
    this.blockPlace.textContent = lines.join("\n");
    this.placeLabel(pointer.x, pointer.y);
  }

  private placeLabel(x: number, y: number): void {
    const { clientWidth, clientHeight } = this.container;
    this.label.style.translate = `${x}px ${y}px`;
    this.label.classList.toggle("left", x > clientWidth / 2);
    this.label.classList.toggle("up", y > clientHeight / 2);
  }
}

/** As the command line tool takes a place. */
function written({ x, y, z }: Position): string {
  return `${x} ${y} ${z}`;
}

function idOfTurtle(sight: Sight): number | undefined {
  const isTurtle = sight?.name.startsWith("computercraft:turtle_");
  return isTurtle ? Number(sight?.state.id) : undefined;
}
