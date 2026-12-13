import {
  Frustum,
  MathUtils,
  PerspectiveCamera,
  Scene,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { SeenWorld } from "../seen-world.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import type { Position } from "../world.ts";
import { Backdrop } from "./backdrop.ts";
import { BlockFaces } from "./block-faces.ts";
import { BlockOutline } from "./block-outline.ts";
import { isMotionReduced } from "./motion.ts";
import { SheetPictures } from "./sheet-picture.ts";
import { TurtleFigure } from "./turtle-figure.ts";

const FIRST_VIEW_FROM = new Vector3(3.5, 4, 5.5);
const FIELD_OF_VIEW = 70;
const TAG_ABOVE_TURTLE = new Vector3(0, 0.8, 0);
const CLOSEST = 1.5;
const EASY_TO_HIT_PX = 24;
const DRAG_PX = 4;

/** The 3D map. It draws only when something in view changes. */
export class MapView {
  private readonly container: HTMLElement;
  private readonly seen: SeenWorld;
  private readonly textures: Textures;
  private readonly renderer = new WebGLRenderer({ antialias: true });
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(FIELD_OF_VIEW, 1, 0.05, 4000);
  private readonly controls: OrbitControls;
  private readonly backdrop = new Backdrop();
  private readonly pictures: SheetPictures;
  private readonly faces: BlockFaces;
  private readonly outline = new BlockOutline();
  private readonly turtle: TurtleFigure;
  private readonly tag = document.createElement("button");
  private readonly label = document.createElement("div");
  private readonly blockName = document.createElement("span");
  private readonly blockPlace = document.createElement("span");
  private coveredOnRight = 0;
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

    this.tag.type = "button";
    this.tag.className = "turtle-tag";
    this.tag.hidden = true;
    this.tag.ariaExpanded = "false";
    this.tag.addEventListener("click", onTurtleClick);
    this.label.className = "block-label";
    this.label.hidden = true;
    this.blockName.className = "name";
    this.blockPlace.className = "place";
    this.label.append(this.blockName, " ", this.blockPlace);
    container.append(this.renderer.domElement, this.tag, this.label);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.minDistance = CLOSEST;
    this.controls.addEventListener("change", () => this.requestFrame());
    this.listenForClicks(onTurtleClick);
    this.listenForPointing();

    new ResizeObserver(() => this.fit()).observe(container);
  }

  blockChanged(position: Position): void {
    this.faces.changed(position);
    this.requestFrame();
  }

  turtleChanged(turtle: Turtle): void {
    this.followTurtle(() => this.turtle.moveTo(turtle, performance.now()));
    this.tag.textContent = `Turtle ${turtle.id}`;
    if (!this.hasTurtle) {
      this.hasTurtle = true;
      this.controls.target.copy(this.turtle.object.position);
      this.camera.position.copy(this.controls.target).add(FIRST_VIEW_FROM);
    }
    this.requestFrame();
  }

  /** Centers the turtle in what's left beside something that covers the map. */
  keepClear(pixelsOnRight: number): void {
    this.coveredOnRight = pixelsOnRight;
    this.fit();
  }

  markSelected(isSelected: boolean): void {
    this.tag.ariaExpanded = String(isSelected);
    if (!isSelected) this.tag.focus();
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

  private isTurtleAt(x: number, y: number): boolean {
    if (!this.hasTurtle) return false;
    const turtle = this.turtle.object.position;
    const onScreen = this.toScreen(turtle);
    if (isBehindCamera(onScreen)) return false;
    const blocksTall =
      2 *
      Math.tan(MathUtils.degToRad(this.camera.fov / 2)) *
      this.camera.position.distanceTo(turtle);
    const halfBlock = this.container.clientHeight / blocksTall / 2;
    const reach = Math.max(halfBlock, EASY_TO_HIT_PX);
    return Math.hypot(x - onScreen.x, y - onScreen.y) < reach;
  }

  private toward({ x, y }: { x: number; y: number }): Vector3 {
    const { clientWidth, clientHeight } = this.container;
    return new Vector3((x / clientWidth) * 2 - 1, 1 - (y / clientHeight) * 2, 0)
      .unproject(this.camera)
      .sub(this.camera.position)
      .normalize();
  }

  private toScreen(point: Vector3): Vector3 {
    const { clientWidth, clientHeight } = this.container;
    const projected = point.clone().project(this.camera);
    projected.x = ((projected.x + 1) / 2) * clientWidth;
    projected.y = ((1 - projected.y) / 2) * clientHeight;
    return projected;
  }

  private followTurtle(move: () => void): void {
    const before = this.turtle.object.position.clone();
    move();
    const moved = this.turtle.object.position.clone().sub(before);
    this.controls.target.add(moved);
    this.camera.position.add(moved);
  }

  private fit(): void {
    const { clientWidth, clientHeight } = this.container;
    this.renderer.setSize(clientWidth, clientHeight);
    this.camera.aspect = clientWidth / clientHeight;
    this.camera.setViewOffset(
      clientWidth,
      clientHeight,
      this.coveredOnRight / 2,
      0,
      clientWidth,
      clientHeight,
    );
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
    let isMoving = false;
    this.followTurtle(() => {
      isMoving = this.turtle.advance(now);
    });
    this.controls.update();
    this.camera.updateMatrixWorld();
    this.backdrop.surround(this.camera.position);
    this.faces.refresh();
    this.placeTag();
    this.nameBlockPointedAt();
    this.pictures.showAt(isMotionReduced() ? 0 : now);
    this.renderer.render(this.scene, this.camera);
    if (isMoving) this.requestFrame();
    else this.keepPicturesMoving(now);
  }

  /** Draws again once a picture in view changes, and never if none does. */
  private keepPicturesMoving(now: number): void {
    clearTimeout(this.nextFrame);
    if (isMotionReduced()) return;
    const { projectionMatrix, matrixWorldInverse } = this.camera;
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

  private nameBlockPointedAt(): void {
    const { pointer } = this;
    const isOnBlock = pointer && !this.isTurtleAt(pointer.x, pointer.y);
    const position = isOnBlock
      ? this.faces.blockAt(this.camera.position, this.toward(pointer))
      : undefined;
    const block = position && this.seen.blockAt(position);
    if (block) {
      const { quads } = this.textures.shapes.at(block, position);
      this.outline.around(position, quads);
    } else {
      this.outline.hide();
    }

    this.label.hidden = !block;
    if (!block || !pointer) return;
    const { x, y, z } = position;
    this.blockName.textContent = this.textures.nameOf(block.name);
    this.blockPlace.textContent = `${x} ${y} ${z}`;
    this.placeLabel(pointer.x, pointer.y);
  }

  private placeLabel(x: number, y: number): void {
    const { clientWidth, clientHeight } = this.container;
    this.label.style.translate = `${x}px ${y}px`;
    this.label.classList.toggle("left", x > clientWidth / 2);
    this.label.classList.toggle("up", y > clientHeight / 2);
  }

  private placeTag(): void {
    const top = this.turtle.object.position.clone().add(TAG_ABOVE_TURTLE);
    const onScreen = this.toScreen(top);
    this.tag.hidden = !this.hasTurtle || isBehindCamera(onScreen);
    this.tag.style.translate = `${onScreen.x}px ${onScreen.y}px`;
  }
}

function isBehindCamera({ z }: Vector3): boolean {
  return z > 1;
}
