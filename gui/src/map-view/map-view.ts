import { PerspectiveCamera, Scene, Vector3, WebGLRenderer } from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { SeenWorld } from "../seen-world.ts";
import {
  type Position,
  plus,
  SIDES,
  type Turtle,
  type Update,
} from "../world.ts";
import { BlockCubes, type View } from "./block-cubes.ts";
import { TurtleFigure } from "./turtle-figure.ts";

const FIRST_VIEW_FROM = new Vector3(11, 20, 23);

/** The 3D map. It draws only when something on it changes. */
export class MapView {
  private readonly renderer = new WebGLRenderer({ antialias: true });
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(30, 1, 1, 4000);
  private readonly controls: OrbitControls;
  private readonly seen = new SeenWorld();
  private readonly cubes = new BlockCubes();
  private readonly turtle = new TurtleFigure();
  private hasTurtle = false;
  private frameRequested = false;

  constructor(container: HTMLElement) {
    this.renderer.setClearColor("#ffffff");
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    container.append(this.renderer.domElement);
    this.scene.add(this.cubes.object, this.turtle.object);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.maxPolarAngle = Math.PI * 0.49;
    this.controls.addEventListener("change", () => this.requestFrame());

    new ResizeObserver(() => this.fit(container)).observe(container);
  }

  apply(update: Update): void {
    if (update.kind === "turtle") this.moveTurtle(update.turtle);
    else this.see(update.position, update.block);
    this.requestFrame();
  }

  show(view: View): void {
    this.cubes.show(view, performance.now());
    this.turtle.showThroughRock(view === "solid");
    this.requestFrame();
  }

  private see(position: Position, block: string | null): void {
    if (!this.seen.see(position, block)) return;
    if (block === null) this.cubes.erase(position);
    else this.cubes.draw(position, block);

    const touching = SIDES.map((side) => plus(position, side));
    for (const cell of [position, ...touching]) {
      this.cubes.setOpenSides(cell, this.seen.openSides(cell));
    }
  }

  private moveTurtle(turtle: Turtle): void {
    this.followTurtle(() => this.turtle.moveTo(turtle, performance.now()));
    if (this.hasTurtle) return;
    this.hasTurtle = true;
    this.controls.target.copy(this.turtle.object.position);
    this.camera.position.copy(this.controls.target).add(FIRST_VIEW_FROM);
  }

  private followTurtle(move: () => void): void {
    const before = this.turtle.object.position.clone();
    move();
    const moved = this.turtle.object.position.clone().sub(before);
    this.controls.target.add(moved);
    this.camera.position.add(moved);
  }

  private fit(container: HTMLElement): void {
    const { clientWidth, clientHeight } = container;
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
    if (moving) this.requestFrame();
  }
}
