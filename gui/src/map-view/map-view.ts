import { Frustum, Scene, WebGLRenderer } from "three";
import type { SeenWorld } from "../seen-world.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import { NOT_SEEN, nameOf, statusOf } from "../words.ts";
import type { Position } from "../world.ts";
import { Backdrop } from "./backdrop.ts";
import { BlockFaces } from "./block-faces.ts";
import { BlockOutline } from "./block-outline.ts";
import { FlightKeys } from "./flight-keys.ts";
import { isMotionReduced } from "./motion.ts";
import { SheetPictures } from "./sheet-picture.ts";
import { TurtleFigure } from "./turtle-figure.ts";
import { TurtleTag } from "./turtle-tag.ts";
import { type Box, Viewpoint } from "./viewpoint.ts";

const EASY_TO_HIT_PX = 24;
const DRAG_PX = 4;
const HINT_MS = 3000;

/** The 3D map. It draws only when something in view changes. */
export class MapView {
  private readonly container: HTMLElement;
  private readonly seen: SeenWorld;
  private readonly textures: Textures;
  private readonly renderer = new WebGLRenderer({
    antialias: true,
    stencil: true, // for the turtle's mark
  });
  private readonly scene = new Scene();
  private readonly view: Viewpoint;
  private readonly keys: FlightKeys;
  private readonly backdrop = new Backdrop();
  private readonly pictures: SheetPictures;
  private readonly faces: BlockFaces;
  private readonly outline = new BlockOutline();
  private readonly turtle: TurtleFigure;
  private readonly tag: TurtleTag;
  private readonly hint = document.createElement("p");
  private readonly label = document.createElement("div");
  private readonly blockName = document.createElement("span");
  private readonly blockPlace = document.createElement("span");
  private cover: Box | undefined;
  private pointer: { x: number; y: number } | undefined;
  private hasTurtle = false;
  private frameRequested = false;
  private nextFrame: number | undefined;

  constructor(
    container: HTMLElement,
    seen: SeenWorld,
    textures: Textures,
    onTurtleClick: () => void,
  ) {
    this.container = container;
    this.seen = seen;
    this.textures = textures;
    this.pictures = new SheetPictures(textures.blockSheet, textures.animations);
    this.faces = new BlockFaces(seen, textures.shapes, this.pictures);
    this.turtle = new TurtleFigure(textures, this.pictures);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.scene.add(
      this.backdrop.object,
      this.faces.object,
      this.outline.object,
      this.turtle.object,
    );

    this.tag = new TurtleTag(onTurtleClick, () => this.goToTurtle());
    this.hint.className = "hint";
    this.hint.role = "status";
    this.label.className = "block-label";
    this.label.hidden = true;
    this.blockName.className = "name";
    this.blockPlace.className = "place";
    this.label.append(this.blockName, " ", this.blockPlace);
    container.append(
      this.renderer.domElement,
      this.tag.element,
      this.hint,
      this.label,
    );

    this.view = new Viewpoint(
      this.renderer.domElement,
      () => this.requestFrame(),
      () => this.tellWayBack(),
    );
    this.keys = new FlightKeys(document, () => this.requestFrame());
    this.listenForClicks(onTurtleClick);
    this.listenForPointing();
    this.listenForWayBack();

    new ResizeObserver(() => this.fit()).observe(container);
  }

  blockChanged(position: Position): void {
    this.faces.changed(position);
    this.view.include(position);
    this.requestFrame();
  }

  turtleChanged(turtle: Turtle): void {
    this.turtle.moveTo(turtle, performance.now());
    this.tag.show(nameOf(turtle), statusOf(turtle, new Date()));
    if (!this.hasTurtle) {
      this.hasTurtle = true;
      this.view.startAt(this.turtle.object.position);
    }
    this.requestFrame();
  }

  /** Centers the turtle beside or above something that covers the map. */
  keepClear(cover: Box | undefined): void {
    this.cover = cover;
    this.fit();
  }

  markSelected(isSelected: boolean): void {
    this.tag.markOpen(isSelected);
    // The name gets the focus only if something had it. After a click on the turtle
    // nothing does, and then flying up with Space would open the screen again.
    const hadFocus = document.activeElement !== document.body;
    if (isSelected) this.view.follow(performance.now());
    else if (hadFocus) this.tag.element.focus();
    this.requestFrame();
  }

  private goToTurtle(): void {
    if (!this.hasTurtle) return;
    this.view.goToTurtle(performance.now());
    this.requestFrame();
  }

  private tellWayBack(): void {
    this.hint.textContent = `Press F to go back to ${this.tag.name}`;
    this.hint.animate({ opacity: [1, 1, 0], offset: [0, 0.7, 1] }, HINT_MS);
  }

  private listenForClicks(onTurtleClick: () => void): void {
    const canvas = this.renderer.domElement;
    const pressed = { x: 0, y: 0 };
    let isDrag = false;
    canvas.addEventListener("pointerdown", ({ offsetX, offsetY }) => {
      pressed.x = offsetX;
      pressed.y = offsetY;
      isDrag = false;
    });
    canvas.addEventListener("pointermove", ({ offsetX, offsetY, buttons }) => {
      if (buttons === 0) {
        const isOver = this.isTurtleAt(offsetX, offsetY);
        canvas.style.cursor = isOver ? "pointer" : "";
      } else if (
        Math.hypot(offsetX - pressed.x, offsetY - pressed.y) > DRAG_PX
      ) {
        isDrag = true;
      }
    });
    canvas.addEventListener("click", ({ offsetX, offsetY }) => {
      if (!isDrag && this.isTurtleAt(offsetX, offsetY)) onTurtleClick();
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

  private listenForWayBack(): void {
    document.addEventListener("keydown", (event) => {
      const isShortcut = event.metaKey || event.ctrlKey || event.altKey;
      if (isShortcut || event.repeat) return;
      if (event.key.toLowerCase() === "f") this.goToTurtle();
    });
  }

  private isTurtleAt(x: number, y: number): boolean {
    if (!this.hasTurtle) return false;
    const turtle = this.turtle.object.position;
    const onScreen = this.view.toScreen(turtle);
    if (!this.view.isInSight(onScreen)) return false;
    const halfBlock = this.view.pixelsPerBlockAt(turtle) / 2;
    const reach = Math.max(halfBlock, EASY_TO_HIT_PX);
    return Math.hypot(x - onScreen.x, y - onScreen.y) < reach;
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
    const { camera } = this.view;
    const { position } = this.turtle.object;
    const isTurtleMoving = this.turtle.advance(now);
    const flight = this.keys.take(now);
    let isViewMoving = this.keys.areHeld;
    if (this.hasTurtle) {
      this.view.fly(flight);
      isViewMoving = this.view.advance(position, now) || isViewMoving;
      this.tag.place(position, this.view);
    }
    this.backdrop.surround(camera.position);
    this.faces.refresh();
    this.nameWhatIsPointedAt();
    this.pictures.showAt(isMotionReduced() ? 0 : now);
    this.renderer.render(this.scene, camera);
    if (isTurtleMoving || isViewMoving) this.requestFrame();
    else this.keepPicturesMoving(now);
  }

  /** Draws again once a picture in view changes, and never if none does. */
  private keepPicturesMoving(now: number): void {
    clearTimeout(this.nextFrame);
    if (isMotionReduced()) return;
    const { projectionMatrix, matrixWorldInverse } = this.view.camera;
    const view = new Frustum().setFromProjectionMatrix(
      projectionMatrix.clone().multiply(matrixWorldInverse),
    );
    const moving = [
      ...this.faces.movingIn(view),
      ...this.turtle.movingIn(view),
    ];
    const wait = this.pictures.untilChange(moving, now);
    if (wait === Infinity) return;
    this.nextFrame = window.setTimeout(() => this.requestFrame(), wait);
  }

  private nameWhatIsPointedAt(): void {
    const { pointer } = this;
    const { position: eye } = this.view.camera;
    const isOnMap = pointer && !this.isTurtleAt(pointer.x, pointer.y);
    const position = isOnMap
      ? this.faces.pointedAt(eye, this.view.toward(pointer))
      : undefined;
    if (position) this.outline.around(position, this.faces.wholeAt(position));
    else this.outline.hide();

    this.label.hidden = !position;
    if (!position || !pointer) return;
    const { x, y, z } = position;
    const block = this.seen.blockAt(position);
    this.blockName.textContent = block
      ? this.textures.nameOf(block.name)
      : NOT_SEEN;
    this.blockPlace.textContent = `${x} ${y} ${z}`;
    this.placeLabel(pointer.x, pointer.y);
  }

  private placeLabel(x: number, y: number): void {
    const { clientWidth, clientHeight } = this.container;
    this.label.style.translate = `${x}px ${y}px`;
    this.label.classList.toggle("left", x > clientWidth / 2);
    this.label.classList.toggle("up", y > clientHeight / 2);
  }
}
