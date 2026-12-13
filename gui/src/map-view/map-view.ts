import {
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
import { type Position, plus, SIDES } from "../world.ts";
import { BlockCubes, type View } from "./block-cubes.ts";
import { sheetTexture } from "./sheet-picture.ts";
import { TurtleFigure } from "./turtle-figure.ts";

const FIRST_VIEW_FROM = new Vector3(11, 20, 23);
const TAG_ABOVE_TURTLE = new Vector3(0, 1.7, 0);
const EASY_TO_HIT_PX = 24;
const DRAG_PX = 4;

/** The 3D map. It draws only when something on it changes. */
export class MapView {
  private readonly container: HTMLElement;
  private readonly seen: SeenWorld;
  private readonly textures: Textures;
  private readonly renderer = new WebGLRenderer({ antialias: true });
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(30, 1, 1, 4000);
  private readonly controls: OrbitControls;
  private readonly cubes: BlockCubes;
  private readonly turtle: TurtleFigure;
  private readonly tag = document.createElement("button");
  private readonly label = document.createElement("div");
  private pointer: { x: number; y: number } | undefined;
  private isNaming = false;
  private hasTurtle = false;
  private frameRequested = false;

  constructor(
    container: HTMLElement,
    seen: SeenWorld,
    textures: Textures,
    onTurtleClick: () => void,
  ) {
    this.container = container;
    this.seen = seen;
    this.textures = textures;
    const sheet = sheetTexture(textures.blockSheet);
    this.cubes = new BlockCubes(textures, sheet);
    this.turtle = new TurtleFigure(textures, sheet);
    this.renderer.setClearColor("#ffffff");
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.scene.add(this.cubes.object, this.turtle.object);

    this.tag.type = "button";
    this.tag.className = "turtle-tag";
    this.tag.hidden = true;
    this.tag.ariaExpanded = "false";
    this.tag.addEventListener("click", onTurtleClick);
    this.label.className = "block-label";
    container.append(this.renderer.domElement, this.tag, this.label);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.maxPolarAngle = Math.PI * 0.49;
    this.controls.addEventListener("change", () => this.requestFrame());
    this.listenForClicks(onTurtleClick);
    this.listenForPointing();

    new ResizeObserver(() => this.fit()).observe(container);
  }

  blockChanged(position: Position): void {
    const block = this.seen.blockAt(position);
    if (block) this.cubes.draw(position, block);
    else this.cubes.erase(position);

    const touching = SIDES.map((side) => plus(position, side));
    for (const cell of [position, ...touching]) {
      this.cubes.setOpenSides(cell, this.seen.openSides(cell));
    }
    this.requestFrame();
  }

  turtleChanged(turtle: Turtle): void {
    this.followTurtle(() => this.turtle.moveTo(turtle, performance.now()));
    this.tag.textContent = `Turtle ${turtle.id}`;
    if (!this.hasTurtle) {
      this.hasTurtle = true;
      this.tag.hidden = false;
      this.controls.target.copy(this.turtle.object.position);
      this.camera.position.copy(this.controls.target).add(FIRST_VIEW_FROM);
    }
    this.requestFrame();
  }

  markSelected(isSelected: boolean): void {
    this.tag.ariaExpanded = String(isSelected);
    if (!isSelected) this.tag.focus();
  }

  show(view: View): void {
    this.cubes.show(view, performance.now());
    this.turtle.showThroughRock(view === "solid");
    this.requestFrame();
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
    const blocksTall =
      2 *
      Math.tan(MathUtils.degToRad(this.camera.fov / 2)) *
      this.camera.position.distanceTo(turtle);
    const halfBlock = this.container.clientHeight / blocksTall / 2;
    const reach = Math.max(halfBlock, EASY_TO_HIT_PX);
    return Math.hypot(x - onScreen.x, y - onScreen.y) < reach;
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
    this.camera.updateProjectionMatrix();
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
    let moving = this.cubes.advance(now);
    this.followTurtle(() => {
      moving = this.turtle.advance(now) || moving;
    });
    this.controls.update();
    this.cubes.keepInView(this.turtle.object.position, this.camera.position);
    this.renderer.render(this.scene, this.camera);
    this.placeTag();
    this.nameBlockPointedAt();
    if (moving) this.requestFrame();
  }

  private async nameBlockPointedAt(): Promise<void> {
    if (this.isNaming) return;
    this.isNaming = true;
    const { pointer, camera, renderer } = this;
    const isOnBlock = pointer && !this.isTurtleAt(pointer.x, pointer.y);
    const position = isOnBlock
      ? await this.cubes.blockAt(pointer, camera, renderer)
      : undefined;
    this.isNaming = false;

    const block = position && this.seen.blockAt(position);
    const { x, y, z } = position ?? {};
    const name = block ? `${this.textures.nameOf(block)} ${x} ${y} ${z}` : "";
    if (this.label.textContent !== name) {
      this.label.textContent = name;
      this.cubes.outline(position);
      this.requestFrame();
    }
    if (pointer) this.placeLabel(pointer.x, pointer.y);
  }

  private placeLabel(x: number, y: number): void {
    const { clientWidth, clientHeight } = this.container;
    this.label.style.translate = `${x}px ${y}px`;
    this.label.classList.toggle("left", x > clientWidth / 2);
    this.label.classList.toggle("up", y > clientHeight / 2);
  }

  private placeTag(): void {
    const top = this.turtle.object.position.clone().add(TAG_ABOVE_TURTLE);
    const { x, y } = this.toScreen(top);
    this.tag.style.translate = `${x}px ${y}px`;
  }
}
