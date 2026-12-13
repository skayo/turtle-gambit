import {
  BoxGeometry,
  type BufferGeometry,
  Color,
  Float32BufferAttribute,
  GreaterDepth,
  Group,
  MathUtils,
  Mesh,
  MeshBasicMaterial,
  Vector3,
} from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Turtle } from "../turtle.ts";
import type { Facing } from "../world.ts";
import { progressOf } from "./motion.ts";

const MOVE_MS = 400;

const SHELL = "#2f9e44";
const SHELL_TOP = "#3fbf58";
const SKIN = "#a6d96a";
const EYE = "#16301b";
const BEHIND_ROCK = "#8fd3a0";

const YAW: Record<Facing, number> = {
  north: 0,
  west: Math.PI / 2,
  south: Math.PI,
  east: -Math.PI / 2,
};

/** The turtle on the map, with its head toward the way it faces. */
export class TurtleFigure {
  readonly object = new Group();

  private readonly silhouette: Mesh;
  private readonly start = new Vector3();
  private readonly end = new Vector3();
  private startYaw = 0;
  private turnBy = 0;
  private startedAt = Number.NEGATIVE_INFINITY;

  constructor() {
    const geometry = turtleGeometry();
    const body = new Mesh(
      geometry,
      new MeshBasicMaterial({ vertexColors: true }),
    );
    this.silhouette = new Mesh(
      geometry,
      new MeshBasicMaterial({
        color: BEHIND_ROCK,
        depthFunc: GreaterDepth,
        depthWrite: false,
      }),
    );
    // After the blocks, so it knows where they hide the turtle, and before the
    // body, so it never draws over it.
    this.silhouette.renderOrder = 1;
    body.renderOrder = 2;
    this.object.add(this.silhouette, body);
    this.object.visible = false;
  }

  showThroughRock(visible: boolean): void {
    this.silhouette.visible = visible;
  }

  moveTo({ position, facing }: Turtle, now: number): void {
    const { x, y, z } = position;
    const firstSight = !this.object.visible;
    this.object.visible = true;

    this.start.copy(this.object.position);
    this.end.set(x, y, z);
    this.startYaw = this.object.rotation.y;
    this.turnBy = shortestTurn(this.startYaw, YAW[facing]);

    const isOneMove = this.start.distanceTo(this.end) < 1.5;
    this.startedAt = isOneMove && !firstSight ? now : Number.NEGATIVE_INFINITY;
    this.advance(now);
  }

  /** Returns whether the turtle is still on its way. */
  advance(now: number): boolean {
    const progress = progressOf(this.startedAt, MOVE_MS, now);
    this.object.position.lerpVectors(this.start, this.end, progress);
    this.object.rotation.y = this.startYaw + this.turnBy * progress;
    return progress < 1;
  }
}

function shortestTurn(from: number, to: number): number {
  return MathUtils.euclideanModulo(to - from + Math.PI, Math.PI * 2) - Math.PI;
}

function turtleGeometry(): BufferGeometry {
  const foot = (x: number, z: number) =>
    box([0.2, 0.14, 0.2], [x, -0.43, z], SKIN);
  return mergeGeometries([
    box([0.74, 0.26, 0.78], [0, -0.23, 0.06], SHELL),
    box([0.52, 0.16, 0.56], [0, -0.02, 0.06], SHELL_TOP),
    box([0.3, 0.26, 0.28], [0, -0.16, -0.45], SKIN),
    box([0.32, 0.07, 0.07], [0, -0.1, -0.53], EYE),
    foot(0.36, -0.24),
    foot(-0.36, -0.24),
    foot(0.36, 0.36),
    foot(-0.36, 0.36),
  ]);
}

function box(
  size: [number, number, number],
  center: [number, number, number],
  color: string,
): BufferGeometry {
  const geometry = new BoxGeometry(...size).translate(...center);
  const normals = geometry.getAttribute("normal");
  const colors: number[] = [];
  for (let i = 0; i < normals.count; i++) {
    const shade =
      normals.getY(i) > 0.5 ? 1 : normals.getX(i) === 0 ? 0.84 : 0.7;
    colors.push(...new Color(color).multiplyScalar(shade).toArray());
  }
  geometry.setAttribute("color", new Float32BufferAttribute(colors, 3));
  return geometry;
}
