import {
  BufferGeometry,
  Float32BufferAttribute,
  type Frustum,
  Group,
  MathUtils,
  Mesh,
  ShaderMaterial,
  Sphere,
  Vector3,
} from "three";
import { type Quad, sideOf } from "../shape.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import type { Facing } from "../world.ts";
import { progressOf } from "./motion.ts";
import { PICTURE, type SheetPictures, tileAsVec4 } from "./sheet-picture.ts";
import { MARKS_TURTLE } from "./turtle-mark.ts";

const MOVE_MS = 400;
const REACH = 2; // of a turtle and its next move, in blocks

const YAW: Record<Facing, number> = {
  north: 0,
  west: Math.PI / 2,
  south: Math.PI,
  east: -Math.PI / 2,
};

const vertexShader = /* glsl */ `
  attribute vec4 tile;
  attribute vec3 color;
  flat varying vec4 vTile;
  varying vec3 vColor;
  varying vec2 vAt;

  // The game lights what moves with two lamps overhead, and not by its sides.
  const vec3 LAMP = normalize(vec3(0.2, 1.0, -0.7));
  const vec3 OTHER_LAMP = normalize(vec3(-0.2, 1.0, 0.7));

  void main() {
    vec3 facing = normalize(mat3(modelMatrix) * normal);
    float lamps = max(dot(facing, LAMP), 0.0) + max(dot(facing, OTHER_LAMP), 0.0);
    vTile = tile;
    vColor = color * min(0.4 + 0.6 * lamps, 1.0);
    vAt = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const fragmentShader = /* glsl */ `
  flat varying vec4 vTile;
  varying vec3 vColor;
  varying vec2 vAt;

  ${PICTURE}

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (shown.a < 0.5) discard;
    gl_FragColor = vec4(shown.rgb * vColor, 1.0);
  }
`;

/** The turtle on the map, as the mod draws it, with what it carries. */
export class TurtleFigure {
  readonly object = new Group();

  private readonly textures: Textures;
  private readonly body: Mesh<BufferGeometry, ShaderMaterial>;
  private look = "";
  private moving: readonly number[] = [];
  private readonly start = new Vector3();
  private readonly end = new Vector3();
  private facing: Facing | undefined;
  private startYaw = 0;
  private turnBy = 0;
  private startedAt = Number.NEGATIVE_INFINITY;

  constructor(textures: Textures, { uniforms }: SheetPictures) {
    this.textures = textures;
    this.body = new Mesh(
      new BufferGeometry(),
      new ShaderMaterial({
        uniforms,
        vertexShader,
        fragmentShader,
        ...MARKS_TURTLE,
      }),
    );
    // After every solid block, so that it marks only where nothing hides it.
    this.body.renderOrder = 1;
    this.object.add(this.body);
    this.object.visible = false;
  }

  moveTo(turtle: Turtle, now: number): void {
    this.dress(turtle);
    const { position, facing } = turtle;
    const end = new Vector3(position.x, position.y, position.z);
    if (facing === this.facing && end.equals(this.end)) return;

    const isFirstSight = this.facing === undefined;
    this.facing = facing;
    this.object.visible = true;
    this.start.copy(this.object.position);
    this.end.copy(end);
    this.startYaw = this.object.rotation.y;
    this.turnBy = shortestTurn(this.startYaw, YAW[facing]);

    const isOneMove = this.start.distanceTo(end) < 1.5;
    const isShown = isOneMove && !isFirstSight;
    this.startedAt = isShown ? now : Number.NEGATIVE_INFINITY;
    this.advance(now);
  }

  /** Returns whether the turtle is still on its way. */
  advance(now: number): boolean {
    const progress = progressOf(this.startedAt, MOVE_MS, now);
    this.object.position.lerpVectors(this.start, this.end, progress);
    this.object.rotation.y = this.startYaw + this.turnBy * progress;
    return progress < 1;
  }

  /** Whether it's in view, or may come into view with the move it's making. */
  isNear(view: Frustum): boolean {
    return view.intersectsSphere(new Sphere(this.object.position, REACH));
  }

  /** The animations on what it carries, if it's in view. */
  movingIn(view: Frustum): readonly number[] {
    return view.intersectsObject(this.body) ? this.moving : [];
  }

  private dress(turtle: Turtle): void {
    const look = JSON.stringify([turtle.isAdvanced, turtle.upgrades]);
    if (look === this.look) return;
    this.look = look;
    const quads = this.textures.turtleOf(turtle);
    this.body.geometry.dispose();
    this.body.geometry = geometryOf(quads);
    this.moving = quads.flatMap(({ tile: [, , , , moving] }) => moving ?? []);
  }
}

function shortestTurn(from: number, to: number): number {
  return MathUtils.euclideanModulo(to - from + Math.PI, Math.PI * 2) - Math.PI;
}

function geometryOf(quads: readonly Quad[]): BufferGeometry {
  const atCorners = (valuesOf: (quad: Quad) => readonly number[]) =>
    quads.flatMap((quad) => quad.corners.flatMap(() => valuesOf(quad)));
  const position = quads
    .flatMap((quad) => quad.corners.flat())
    .map((end) => end - 0.5);
  const normal = atCorners(normalOf);
  const uv = quads.flatMap((quad) => quad.uv.flat());
  const tile = atCorners((quad) => tileAsVec4(quad.tile));
  const color = atCorners((quad) => quad.color);
  const index = quads.flatMap((_, i) =>
    [0, 1, 2, 0, 2, 3].map((corner) => i * 4 + corner),
  );

  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(position, 3));
  geometry.setAttribute("normal", new Float32BufferAttribute(normal, 3));
  geometry.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  geometry.setAttribute("tile", new Float32BufferAttribute(tile, 4));
  geometry.setAttribute("color", new Float32BufferAttribute(color, 3));
  geometry.setIndex(index);
  return geometry;
}

function normalOf({ direction }: Quad): readonly number[] {
  const { x, y, z } = sideOf(direction);
  return [x, y, z];
}
