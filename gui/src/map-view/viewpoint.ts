import { Box3, Frustum, MathUtils, PerspectiveCamera, Vector3 } from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type { Position } from "../world.ts";
import { progressOf } from "./motion.ts";
import { NEAREST } from "./ray.ts";

export type Size = { width: number; height: number };
export type Box = { left: number; top: number; right: number; bottom: number };

/** How many seconds to fly each way. Less than none is the opposite way. */
export type Flight = {
  ahead: number;
  right: number;
  up: number;
  lookRight: number;
  lookUp: number;
  closer: number;
};

const CLOSE_UP = new Vector3(3.5, 4, 5.5);
const CLOSEST = 1.5;
const FARTHEST_AT_FIRST = 32;
const FIELD_OF_VIEW = 70;
// How many blocks fit in the window's height from one block away.
const BLOCKS_TALL_AT_1 = 2 * Math.tan(MathUtils.degToRad(FIELD_OF_VIEW / 2));
const SLIP_PX = 4;
const GLIDE_MS = 500;
// As fast as in the game from the usual distance, and faster from farther away.
const DISTANCES_A_SECOND = 1.4;
const TURN_A_SECOND = Math.PI / 2;
const HALVINGS_A_SECOND = 2.5;

/**
 * Where the map is seen from. It follows one turtle until someone drags or flies
 * it away, and then stays put until it's sent back, or to another turtle.
 */
export class Viewpoint {
  readonly camera = new PerspectiveCamera(FIELD_OF_VIEW, 1, NEAREST, 100_000);

  private readonly controls: OrbitControls;
  private readonly onLetGo: () => void;
  private readonly seen = new Box3();
  private readonly turtle = new Vector3();
  private size: Size = { width: 1, height: 1 };
  private cover: Box | undefined;
  private isLetGo = false;
  private glide:
    | { since: number; away: Vector3; from: number; to: number }
    | undefined;

  constructor(canvas: HTMLElement, onMove: () => void, onLetGo: () => void) {
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.minDistance = CLOSEST;
    this.controls.addEventListener("change", onMove);
    this.onLetGo = onLetGo;
  }

  startAt(turtle: Vector3): void {
    this.turtle.copy(turtle);
    this.controls.target.copy(turtle);
    this.camera.position.copy(turtle).add(CLOSE_UP);
  }

  /** Lets the view be dragged this far, and back away until this fits too. */
  include({ x, y, z }: Position): void {
    this.seen.expandByPoint(new Vector3(x, y, z));
  }

  /** Fills a window, with the turtle in the middle of what nothing covers. */
  fit(window: Size, cover: Box | undefined): void {
    this.size = window;
    this.cover = cover;
    const { width, height } = window;
    const { clear } = this;
    this.camera.aspect = width / height;
    this.camera.setViewOffset(
      width,
      height,
      (width - clear.width) / 2,
      (height - clear.height) / 2,
      width,
      height,
    );
  }

  get window(): Size {
    return this.size;
  }

  /** The larger part of the window beside or above what covers it. */
  get clear(): Size {
    const { window, cover } = this;
    if (!cover) return window;
    const beside = { width: cover.left, height: window.height };
    const above = { width: window.width, height: cover.top };
    return narrowest(beside) > narrowest(above) ? beside : above;
  }

  /** Whether a turtle is in the middle, or on its way there. */
  get isFollowing(): boolean {
    return !this.isLetGo;
  }

  /** Brings a turtle to the middle and follows it, from as far away as now. */
  follow(turtle: Vector3, now: number): void {
    const isThere = this.isFollowing && this.slipFrom(turtle) <= SLIP_PX;
    if (!isThere) this.glideTo(turtle, now, this.controls.getDistance());
  }

  /** Brings a turtle to the middle and follows it, from up close. */
  goTo(turtle: Vector3, now: number): void {
    const distance = this.controls.getDistance();
    this.glideTo(turtle, now, Math.min(distance, CLOSE_UP.length()));
  }

  /** Flies as in spectator mode, where ahead is level even while looking down. */
  fly({ ahead, right, up, lookRight, lookUp, closer }: Flight): void {
    const { controls, camera } = this;
    const pace = controls.getDistance() * DISTANCES_A_SECOND;
    const step = new Vector3(right, up, -ahead)
      .applyAxisAngle(camera.up, controls.getAzimuthalAngle())
      .multiplyScalar(pace);
    controls.target.add(step);
    camera.position.add(step);
    controls.rotateLeft(lookRight * TURN_A_SECOND);
    controls.rotateUp(-lookUp * TURN_A_SECOND);
    controls.dollyIn(0.5 ** (closer * HALVINGS_A_SECOND));
  }

  /** Keeps up with the turtle. Returns whether the view is still moving. */
  advance(turtle: Vector3, now: number): boolean {
    const { controls, glide } = this;
    const center = controls.target.clone();
    let distance = controls.getDistance();
    // Only a drag or a flight moves the center off the turtle.
    if (this.isFollowing && !glide && this.slipFrom(this.turtle) > SLIP_PX) {
      this.isLetGo = true;
      this.onLetGo();
    }

    if (glide) {
      const left = (1 - progressOf(glide.since, GLIDE_MS, now)) ** 3;
      center.copy(turtle).addScaledVector(glide.away, left);
      distance = MathUtils.lerp(glide.to, glide.from, left);
      if (left === 0) this.glide = undefined;
    } else if (this.isFollowing) {
      center.add(turtle).sub(this.turtle);
    }
    this.turtle.copy(turtle);
    this.seen.expandByPoint(turtle).clampPoint(center, center);
    this.moveTo(center, distance);
    return this.glide !== undefined;
  }

  /** Where a point shows in the window, with a z over 1 behind the camera. */
  toScreen(point: Vector3): Vector3 {
    const { width, height } = this.window;
    const projected = point.clone().project(this.camera);
    projected.x = ((projected.x + 1) / 2) * width;
    projected.y = ((1 - projected.y) / 2) * height;
    return projected;
  }

  /** The direction of what shows at a place in the window. */
  toward({ x, y }: { x: number; y: number }): Vector3 {
    const { width, height } = this.window;
    return new Vector3((x / width) * 2 - 1, 1 - (y / height) * 2, 0)
      .unproject(this.camera)
      .sub(this.camera.position)
      .normalize();
  }

  /** All that the window shows, near and far. */
  get inView(): Frustum {
    const { projectionMatrix, matrixWorldInverse } = this.camera;
    return new Frustum().setFromProjectionMatrix(
      projectionMatrix.clone().multiply(matrixWorldInverse),
    );
  }

  /** Whether a place from `toScreen` is in the window, with nothing over it. */
  isInSight({ x, y, z }: Vector3): boolean {
    const { window, cover } = this;
    const { width: right, height: bottom } = window;
    const isInWindow = isInside({ left: 0, top: 0, right, bottom }, x, y);
    return z <= 1 && isInWindow && !(cover && isInside(cover, x, y));
  }

  pixelsPerBlockAt(point: Vector3): number {
    const distance = this.camera.position.distanceTo(point);
    return this.window.height / (BLOCKS_TALL_AT_1 * distance);
  }

  private glideTo(turtle: Vector3, since: number, to: number): void {
    const away = this.controls.target.clone().sub(turtle);
    const from = this.controls.getDistance();
    this.glide = { since, away, from, to };
    this.turtle.copy(turtle);
    this.isLetGo = false;
  }

  /** How many pixels the middle of the view is off a place. */
  private slipFrom(place: Vector3): number {
    const { target } = this.controls;
    return target.distanceTo(place) * this.pixelsPerBlockAt(target);
  }

  private moveTo(center: Vector3, distance: number): void {
    const { target } = this.controls;
    const { position } = this.camera;
    const offset = position.clone().sub(target).setLength(distance);
    target.copy(center);
    position.copy(center).add(offset);
    this.controls.maxDistance = this.farthest;
    this.controls.update();
    this.camera.updateMatrixWorld();
  }

  /** Far enough to see everything seen so far, wherever the center is. */
  private get farthest(): number {
    const across = this.seen.getSize(new Vector3()).length();
    const blocksWideAt1 = BLOCKS_TALL_AT_1 * this.camera.aspect;
    const fits = (2 * across) / Math.min(BLOCKS_TALL_AT_1, blocksWideAt1);
    return Math.max(fits, FARTHEST_AT_FIRST);
  }
}

function narrowest({ width, height }: Size): number {
  return Math.min(width, height);
}

function isInside(box: Box, x: number, y: number): boolean {
  return x > box.left && x < box.right && y > box.top && y < box.bottom;
}
