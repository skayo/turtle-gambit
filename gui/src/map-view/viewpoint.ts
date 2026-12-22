import {
  Box3,
  Frustum,
  MathUtils,
  PerspectiveCamera,
  Spherical,
  Vector2,
  Vector3,
} from "three";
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
// From none at all to halfway around, either way.
const TURNS = [0, 1, -1, 2, -2, 3, -3, 4].map(
  (eighth) => (eighth * Math.PI) / 4,
);
/** How steeply to look down, or up if that's less than none. */
const SLOPES = [75, 60, 45, 30, 15, 0, -30, -60].map(MathUtils.degToRad);
const HALVINGS_A_SECOND = 2.5;

/** How far to go around what's looked at, and how far up over it. */
type Turn = { around: number; up: number };

const NO_TURN: Turn = { around: 0, up: 0 };

/** Where the view goes by itself, from where it was. */
type Glide = {
  since: number;
  /** The place it ends at, unless it follows the turtle. */
  stop?: Vector3;
  away: Vector3;
  turn: Turn;
  from: number;
  to: number;
  lensFrom: Vector2;
  lensTo: Vector2;
  /** The share of it that's left. */
  left: number;
};

/**
 * Where the map is seen from. It follows one turtle until someone drags or flies
 * it away, and then stays put until it's sent back, or to another turtle. What
 * covers the map never moves it.
 */
export class Viewpoint {
  readonly camera = new PerspectiveCamera(FIELD_OF_VIEW, 1, NEAREST, 100_000);

  private readonly controls: OrbitControls;
  private readonly onLetGo: () => void;
  private readonly canSee: (eye: Vector3, place: Vector3) => boolean;
  private readonly seen = new Box3();
  private readonly ahead = new Box3();
  /** What it turned around when it last moved by itself. */
  private readonly pivot = new Vector3();
  /**
   * How far the turtle is off the pivot to the right, up, and back, as a share of
   * the distance. While that stays the same, so does its place in the window.
   */
  private readonly aside = new Vector3();
  private readonly heldAside = new Vector3();
  /** How far the middle of the view is off the window's, as a share of that. */
  private readonly lens = new Vector2();
  /** How far away the middle is, as a share of the distance to the pivot. */
  private middleAt = 1;
  /** It may stay this far out, though what covers the map or the pivot changed. */
  private mayStayAt = 0;
  private size: Size = { width: 1, height: 1 };
  private cover: Box | undefined;
  private isLetGo = false;
  private glide: Glide | undefined;

  constructor(
    canvas: HTMLElement,
    onMove: () => void,
    onLetGo: () => void,
    canSee: (eye: Vector3, place: Vector3) => boolean,
  ) {
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.minDistance = CLOSEST;
    this.controls.addEventListener("change", onMove);
    this.onLetGo = onLetGo;
    this.canSee = canSee;
  }

  startAt(turtle: Vector3): void {
    this.controls.target.copy(turtle);
    this.camera.position.copy(turtle).add(CLOSE_UP);
    this.shiftLens(this.lensToClear);
    const distance = CLOSE_UP.length();
    this.moveTo(turtle, distance, this.turnToSee([turtle], turtle, distance));
  }

  /** Lets the view be dragged this far, and back away until this fits too. */
  include({ x, y, z }: Position): void {
    this.seen.expandByPoint(new Vector3(x, y, z));
  }

  /** The same for the work ahead, until there's other work. */
  includeWork(corners: readonly Position[]): void {
    this.ahead.setFromPoints(
      corners.map(({ x, y, z }) => new Vector3(x, y, z)),
    );
    this.mayStayAt = 0;
  }

  /** Fills a window, and leaves the view's middle at the same share of it. */
  fit(window: Size): void {
    this.size = window;
    this.camera.aspect = window.width / window.height;
    this.shiftLens(this.lens);
  }

  /**
   * Says what's over the map. That moves nothing, but from now on the view goes
   * to the middle of what's left.
   */
  keepClear(cover: Box | undefined): void {
    this.cover = cover;
    this.mayStayAt = this.controls.getDistance();
  }

  get window(): Size {
    return this.size;
  }

  /** The roomiest part of the window on one side of what covers it. */
  get clear(): Box {
    const { size, cover } = this;
    const all = { left: 0, top: 0, right: size.width, bottom: size.height };
    if (!cover) return all;
    const sides = [
      { ...all, right: cover.left },
      { ...all, left: cover.right },
      { ...all, bottom: cover.top },
      { ...all, top: cover.bottom },
    ];
    return sides.reduce((a, b) => (narrowest(b) > narrowest(a) ? b : a));
  }

  /** The place that the view looks at, also after it follows another turtle. */
  get middle(): Vector3 {
    const { position } = this.camera;
    return position.clone().lerp(this.controls.target, this.middleAt);
  }

  get isFollowing(): boolean {
    return !this.isLetGo;
  }

  /** Whether it went to the turtle that it follows, or is on its way there. */
  get isAtTurtle(): boolean {
    return this.isFollowing && this.heldAside.lengthSq() === 0;
  }

  get isOnItsWay(): boolean {
    return this.glide !== undefined;
  }

  /** Follows a turtle from now on, from where it is in the window. */
  follow(turtle: Vector3): void {
    const { camera, controls } = this;
    const { position: eye } = camera;
    const before = controls.getDistance();
    const ahead = camera.getWorldDirection(new Vector3());
    // As deep as the turtle, so that the wheel gets as close to it as to any other.
    const depth = turtle.clone().sub(eye).dot(ahead);
    const distance = Math.max(depth, CLOSEST);
    controls.target.copy(eye).addScaledVector(ahead, distance);
    this.pivot.copy(controls.target);
    this.middleAt *= before / distance;
    this.mayStayAt = distance;
    this.glide = undefined;
    this.holdOnTo(this.asAside(turtle.clone().sub(this.pivot)));
  }

  /** Brings a turtle to the middle and follows it, from up close. */
  goTo(turtle: Vector3, now: number): void {
    this.glide = this.wayUpTo(turtle, now);
    this.holdOnTo(new Vector3());
  }

  /** Brings a place to the middle and stays there, from up close. */
  stopAt(place: Vector3, now: number): void {
    this.glide = { ...this.wayUpTo(place, now), stop: place };
    this.letGo();
  }

  /**
   * Stays where all that's between two corners fits beside what covers the map, on
   * the side where the most of those corners can be seen.
   */
  showAll(low: Vector3, high: Vector3, now: number): void {
    const middle = low.clone().lerp(high, 0.5);
    const radius = low.distanceTo(high) / 2 + 1;
    const halfAngle = Math.atan(this.blocksClearAt1 / 2);
    const distance = radius / Math.sin(halfAngle);
    const turn = this.turnToSee(cornersOf(low, high), middle, distance);
    this.glide = { ...this.wayTo(middle, now, distance, turn), stop: middle };
    this.letGo();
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
    if (this.isFollowing && !glide) {
      // Only a drag or a flight moves the pivot, and never a turn or the wheel.
      this.aside.sub(this.asAside(center.clone().sub(this.pivot)));
      if (this.slip > SLIP_PX) this.letGo();
    }

    let turn = NO_TURN;
    this.seen.expandByPoint(turtle);
    if (glide) {
      const left = (1 - progressOf(glide.since, GLIDE_MS, now)) ** 3;
      center.copy(glide.stop ?? turtle).addScaledVector(glide.away, left);
      distance = MathUtils.lerp(glide.to, glide.from, left);
      const share = glide.left - left;
      const { around, up } = glide.turn;
      turn = { around: around * share, up: up * share };
      this.shiftLens(glide.lensTo.clone().lerp(glide.lensFrom, left));
      glide.left = left;
      if (left === 0) this.glide = undefined;
    }
    if (this.isFollowing && !glide) {
      const off = this.aside.clone().multiplyScalar(distance);
      center.copy(turtle).sub(off.applyQuaternion(this.camera.quaternion));
    } else {
      // Beside a turtle at the edge, it can be out of reach, and mustn't jump back.
      this.reach.expandByPoint(this.pivot).clampPoint(center, center);
    }
    this.moveTo(center, distance, turn);
    // The wheel goes toward the turtle that's followed, or else toward the pointer.
    this.controls.zoomToCursor = this.isLetGo;
    return this.isOnItsWay;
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

  /** What a block at a place fills in the window. */
  boxAround(place: Vector3): Box {
    const { width, height } = this.window;
    const ends = [-0.5, 0.5];
    const corners = ends.flatMap((x) =>
      ends.flatMap((y) =>
        ends.map((z) => this.toScreen(new Vector3(x, y, z).add(place))),
      ),
    );
    const isAroundCamera = corners.some(({ z }) => z > 1);
    if (isAroundCamera)
      return { left: 0, top: 0, right: width, bottom: height };
    const { min, max } = new Box3().setFromPoints(corners);
    return { left: min.x, top: min.y, right: max.x, bottom: max.y };
  }

  /** Whether a place from `toScreen` is in the window, covered or not. */
  isInWindow({ x, y, z }: Vector3): boolean {
    const { width: right, height: bottom } = this.window;
    return z <= 1 && isInside({ left: 0, top: 0, right, bottom }, x, y);
  }

  /** The same, with nothing over it. */
  isInSight(at: Vector3): boolean {
    const { cover } = this;
    return this.isInWindow(at) && !(cover && isInside(cover, at.x, at.y));
  }

  pixelsPerBlockAt(point: Vector3): number {
    const distance = this.camera.position.distanceTo(point);
    return this.window.height / (BLOCKS_TALL_AT_1 * distance);
  }

  private holdOnTo(aside: Vector3): void {
    this.aside.copy(aside);
    this.heldAside.copy(aside);
    this.isLetGo = false;
  }

  private letGo(): void {
    if (this.isLetGo) return;
    this.isLetGo = true;
    this.onLetGo();
  }

  private wayUpTo(place: Vector3, now: number): Glide {
    const to = Math.min(this.controls.getDistance(), CLOSE_UP.length());
    return this.wayTo(place, now, to, this.turnToSee([place], place, to));
  }

  private wayTo(place: Vector3, since: number, to: number, turn: Turn): Glide {
    const away = this.controls.target.clone().sub(place);
    const from = this.controls.getDistance();
    const [lensFrom, lensTo] = [this.lens.clone(), this.lensToClear];
    this.middleAt = 1;
    return { since, away, turn, from, to, lensFrom, lensTo, left: 1 };
  }

  /**
   * The least that the view has to turn to see these places from this far, or the
   * most of them. It doesn't turn if it can't see any.
   */
  private turnToSee(
    places: readonly Vector3[],
    middle: Vector3,
    distance: number,
  ): Turn {
    const { camera, controls } = this;
    const offset = camera.position.clone().sub(controls.target);
    let [best, most] = [NO_TURN, 0];
    for (const turn of turnsFrom(offset)) {
      const eye = turned(offset, turn).setLength(distance).add(middle);
      const seen = places.filter((place) => this.canSee(eye, place)).length;
      if (seen > most) [best, most] = [turn, seen];
      if (most === places.length) break;
    }
    return best;
  }

  /** How many pixels the turtle was moved off its place in the window by hand. */
  private get slip(): number {
    const blocks = this.aside.distanceTo(this.heldAside);
    return (blocks * this.window.height) / BLOCKS_TALL_AT_1;
  }

  /** A way in the world as `aside` has it. */
  private asAside(way: Vector3): Vector3 {
    const { quaternion } = this.camera;
    return way
      .clone()
      .applyQuaternion(quaternion.clone().invert())
      .divideScalar(this.controls.getDistance());
  }

  /** The shift that brings the view's middle to that of what nothing covers. */
  private get lensToClear(): Vector2 {
    const { width, height } = this.window;
    const { left, top, right, bottom } = this.clear;
    return new Vector2(
      (left + right - width) / (2 * width),
      (top + bottom - height) / (2 * height),
    );
  }

  private shiftLens({ x, y }: Vector2): void {
    const { width, height } = this.window;
    this.lens.set(x, y);
    const [left, up] = [-x * width, -y * height];
    this.camera.setViewOffset(width, height, left, up, width, height);
  }

  private moveTo(center: Vector3, distance: number, turn: Turn): void {
    const { target } = this.controls;
    const { position } = this.camera;
    const offset = turned(position.clone().sub(target), turn);
    target.copy(center);
    position.copy(center).add(offset.setLength(distance));
    this.controls.maxDistance = Math.max(this.farthest, this.mayStayAt);
    this.controls.update();
    this.pivot.copy(target);
    this.camera.updateMatrixWorld();
  }

  /** All that there is to look at. */
  get reach(): Box3 {
    return this.seen.clone().union(this.ahead);
  }

  /** Far enough to see all of that, wherever the center is. */
  private get farthest(): number {
    const across = this.reach.getSize(new Vector3()).length();
    return Math.max((2 * across) / this.blocksClearAt1, FARTHEST_AT_FIRST);
  }

  /** How many blocks fit beside what covers the map, from one block away. */
  private get blocksClearAt1(): number {
    return (BLOCKS_TALL_AT_1 * narrowest(this.clear)) / this.window.height;
  }
}

function turned(offset: Vector3, { around, up }: Turn): Vector3 {
  const { radius, phi, theta } = new Spherical().setFromVector3(offset);
  const side = new Spherical(radius, phi - up, theta + around).makeSafe();
  return new Vector3().setFromSpherical(side);
}

/**
 * Every turn to try, the least first: those that leave the view as steep as it is,
 * then the others, and last those that end below what's shown.
 */
function turnsFrom(offset: Vector3): Turn[] {
  const slope = Math.PI / 2 - new Spherical().setFromVector3(offset).phi;
  const ups = [0, ...SLOPES.map((other) => other - slope)];
  const turns = ups.flatMap((up) => TURNS.map((around) => ({ around, up })));
  const costOf = ({ around, up }: Turn) => {
    const group = up === 0 ? 0 : slope + up >= 0 ? 1 : 2;
    return group * 2 * Math.PI + Math.abs(around) + Math.abs(up);
  };
  return turns.sort((a, b) => costOf(a) - costOf(b));
}

function cornersOf(low: Vector3, high: Vector3): Vector3[] {
  return [low.x, high.x].flatMap((x) =>
    [low.y, high.y].flatMap((y) =>
      [low.z, high.z].map((z) => new Vector3(x, y, z)),
    ),
  );
}

function narrowest({ left, top, right, bottom }: Box): number {
  return Math.min(right - left, bottom - top);
}

function isInside(box: Box, x: number, y: number): boolean {
  return x > box.left && x < box.right && y > box.top && y < box.bottom;
}
