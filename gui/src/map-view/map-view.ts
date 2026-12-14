import { type Frustum, Scene, Vector3, WebGLRenderer } from "three";
import { boundsOf } from "../region.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import type { Quad } from "../shape.ts";
import { isPlainPress } from "../shortcuts.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import { NOT_PLACED, NOT_SEEN } from "../words.ts";
import type { Preview, WorkLeft } from "../work-left.ts";
import type { Position } from "../world.ts";
import { Backdrop } from "./backdrop.ts";
import { asSeen, BlockFaces } from "./block-faces.ts";
import { BlockOutline } from "./block-outline.ts";
import { ChunkBorders, chunkOf } from "./chunk-borders.ts";
import { FlightKeys } from "./flight-keys.ts";
import { isMotionReduced } from "./motion.ts";
import { SheetPictures } from "./sheet-picture.ts";
import { type ShownTurtle, ShownTurtles } from "./shown-turtles.ts";
import { ShownWork } from "./shown-work.ts";
import { type Box, Viewpoint } from "./viewpoint.ts";

const DRAG_PX = 4;
const HINT_MS = 3000;

/** The block under the pointer, or the place, with all its faces. */
type PointedAt = {
  position: Position;
  name: string;
  note: string;
  whole: readonly Quad[];
};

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
  private readonly backdrop = new Backdrop();
  private readonly pictures: SheetPictures;
  private readonly faces: BlockFaces;
  private readonly work: ShownWork;
  private readonly outline = new BlockOutline();
  private readonly borders = new ChunkBorders();
  private readonly turtles: ShownTurtles;
  private readonly hint = document.createElement("p");
  private readonly label = document.createElement("div");
  private readonly blockName = document.createElement("span");
  private readonly blockPlace = document.createElement("span");
  private cover: Box | undefined;
  private pointer: { x: number; y: number } | undefined;
  private followed: ShownTurtle | undefined;
  private isScreenOpen = false;
  private frameRequested = false;
  private nextFrame: number | undefined;

  /** The corner is a part of the page over the map, which no name goes under. */
  constructor(
    container: HTMLElement,
    corner: HTMLElement,
    seen: SeenWorld,
    textures: Textures,
    onOpen: (id: number) => void,
  ) {
    this.container = container;
    this.corner = corner;
    this.seen = seen;
    this.textures = textures;
    this.pictures = new SheetPictures(textures.blockSheet, textures.animations);
    const blocks = { blockAt: (position: Position) => this.blockAt(position) };
    const passes = [asSeen(this.pictures)];
    this.faces = new BlockFaces(blocks, textures.shapes, passes);
    this.work = new ShownWork(textures.shapes, this.pictures);
    this.turtles = new ShownTurtles(textures, this.pictures, onOpen, () =>
      this.goBack(),
    );
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.scene.add(
      this.backdrop.object,
      this.faces.object,
      this.work.object,
      this.outline.object,
      this.borders.object,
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
    this.faces.changed(position);
    this.work.changed(position);
    this.view.include(position);
    this.requestFrame();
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
    const shown = this.turtles.show(turtle, performance.now());
    this.view.include(turtle.position);
    if (!this.followed) {
      this.turnTo(shown);
      this.view.startAt(shown.figure.object.position);
    }
    this.requestFrame();
  }

  /** The turtle that the view follows, or followed before it was moved away. */
  get followedId(): number | undefined {
    return this.followed?.id;
  }

  isFollowing(id: number): boolean {
    return id === this.followed?.id && this.view.isFollowing;
  }

  /** Follows a turtle from now on, from as far away as now. */
  follow(id: number): void {
    const turtle = this.turtles.get(id);
    if (!turtle) return;
    this.turnTo(turtle);
    this.view.follow(turtle.figure.object.position, performance.now());
  }

  /** Follows a turtle from now on, from up close. */
  goTo(id: number): void {
    const turtle = this.turtles.get(id);
    if (!turtle) return;
    this.turnTo(turtle);
    this.view.goTo(turtle.figure.object.position, performance.now());
  }

  /** Centers the turtle beside or above something that covers the map. */
  keepClear(cover: Box | undefined): void {
    this.cover = cover;
    this.fit();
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
    if (this.followed) this.goTo(this.followed.id);
  }

  private tellWayBack(): void {
    this.say(`Press F to go back to ${this.followed?.tag.name}`);
  }

  private say(words: string): void {
    this.hint.textContent = words;
    this.hint.animate({ opacity: [1, 1, 0], offset: [0, 0.7, 1] }, HINT_MS);
  }

  private toggleBorders(): void {
    this.borders.toggle();
    this.say(`Chunk borders: ${this.borders.areShown ? "shown" : "hidden"}`);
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
    const pressed = { x: 0, y: 0 };
    let isDrag = false;
    let startedOnTurtle = false;
    canvas.addEventListener("pointerdown", ({ offsetX, offsetY }) => {
      pressed.x = offsetX;
      pressed.y = offsetY;
      isDrag = false;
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
      if (detail === 1) startedOnTurtle = turtle !== undefined;
      if (turtle && !isDrag) onOpen(turtle.id);
    });
    canvas.addEventListener("dblclick", ({ offsetX, offsetY }) => {
      const pointedAt = this.pointedAt({ x: offsetX, y: offsetY });
      // The first click on a turtle opens its screen, which moves the map.
      if (startedOnTurtle || !pointedAt) return;
      const { x, y, z } = pointedAt.position;
      this.view.stopAt(new Vector3(x, y, z), performance.now());
      this.requestFrame();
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
      if (key === "c") this.copyPlace();
    });
  }

  /** What's seen at a place, apart from turtles that show where they are now. */
  private blockAt(position: Position): Sight {
    const sight = this.seen.blockAt(position);
    const isTurtle = sight?.name.startsWith("computercraft:turtle_");
    return isTurtle && this.turtles.get(Number(sight?.state.id)) ? null : sight;
  }

  private fit(): void {
    const { clientWidth: width, clientHeight: height } = this.container;
    this.renderer.setSize(width, height);
    this.view.fit({ width, height }, this.cover);
    const { clear } = this.view;
    this.hint.style.left = `${clear.width / 2}px`;
    this.hint.style.top = `${clear.height}px`;
    this.draw();
  }

  private requestFrame(): void {
    if (this.frameRequested) return;
    this.frameRequested = true;
    requestAnimationFrame(() => {
      this.frameRequested = false;
      this.draw();
    });
  }

  private draw(): void {
    const now = performance.now();
    const { view, turtles, followed } = this;
    const { camera } = view;
    const moving = turtles.advance(now);
    const flight = this.keys.take(now);
    let isViewMoving = this.keys.areHeld;
    if (followed) {
      view.fly(flight);
      const { position } = followed.figure.object;
      isViewMoving = view.advance(position, now) || isViewMoving;
      const corner = this.corner.getBoundingClientRect();
      turtles.placeNames(view, followed, corner);
    }
    turtles.glowUnless((place) => this.faces.canSee(camera.position, place));
    this.backdrop.surround(camera.position);
    this.faces.refresh(camera.position);
    this.work.refresh();
    this.borders.around(view.middle);
    this.nameWhatIsPointedAt();
    this.pictures.showAt(isMotionReduced() ? 0 : now);
    this.renderer.render(this.scene, camera);
    const { inView } = view;
    const isTurtleMoving = moving.some(
      (turtle) => turtle === followed || turtle.figure.isNear(inView),
    );
    if (isTurtleMoving || isViewMoving) this.requestFrame();
    else this.keepPicturesMoving(inView, now);
  }

  /** Draws again once a picture in view changes, and never if none does. */
  private keepPicturesMoving(view: Frustum, now: number): void {
    clearTimeout(this.nextFrame);
    if (isMotionReduced()) return;
    const moving = [
      ...this.faces.movingIn(view),
      ...this.work.movingIn(view),
      ...this.turtles.movingIn(view),
    ];
    const wait = this.pictures.untilChange(moving, now);
    if (wait === Infinity) return;
    this.nextFrame = window.setTimeout(() => this.requestFrame(), wait);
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
    return { position, name, note: "", whole: this.faces.wholeAt(position) };
  }

  private nameWhatIsPointedAt(): void {
    const { pointer } = this;
    const pointedAt = pointer && this.pointedAt(pointer);
    if (pointedAt) this.outline.around(pointedAt.position, pointedAt.whole);
    else this.outline.hide();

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
