import {
  BufferGeometry,
  Float32BufferAttribute,
  GreaterDepth,
  Group,
  MathUtils,
  Mesh,
  MeshBasicMaterial,
  ShaderMaterial,
  type Texture,
  Vector3,
} from "three";
import { DIRECTIONS, type Quad } from "../shape.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import { type Facing, type Position, SIDES } from "../world.ts";
import { carriedItem } from "./carried-item.ts";
import { progressOf } from "./motion.ts";
import { PICTURE } from "./sheet-picture.ts";

const MOVE_MS = 400;
const BEHIND_ROCK = "#8fd3a0";

const YAW: Record<Facing, number> = {
  north: 0,
  west: Math.PI / 2,
  south: Math.PI,
  east: -Math.PI / 2,
};

const vertexShader = /* glsl */ `
  attribute vec3 tile;
  attribute vec3 color;
  flat varying vec3 vTile;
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
  flat varying vec3 vTile;
  varying vec3 vColor;
  varying vec2 vAt;

  ${PICTURE}

  void main() {
    gl_FragColor = vec4(picture(vTile, vAt).rgb * vColor, 1.0);
  }
`;

/** The turtle on the map, as the mod draws it, with what it carries. */
export class TurtleFigure {
  readonly object = new Group();

  private readonly textures: Textures;
  private readonly body: Mesh<BufferGeometry, ShaderMaterial>;
  private readonly silhouette: Mesh<BufferGeometry, MeshBasicMaterial>;
  private look = "";
  private readonly start = new Vector3();
  private readonly end = new Vector3();
  private startYaw = 0;
  private turnBy = 0;
  private startedAt = Number.NEGATIVE_INFINITY;

  constructor(textures: Textures, sheet: Texture) {
    this.textures = textures;
    this.body = new Mesh(
      new BufferGeometry(),
      new ShaderMaterial({
        uniforms: { sheet: { value: sheet } },
        vertexShader,
        fragmentShader,
      }),
    );
    this.silhouette = new Mesh(
      this.body.geometry,
      new MeshBasicMaterial({
        color: BEHIND_ROCK,
        depthFunc: GreaterDepth,
        depthWrite: false,
      }),
    );
    // After the blocks, so it knows where they hide the turtle, and before the
    // body, so it never draws over it.
    this.silhouette.renderOrder = 1;
    this.body.renderOrder = 2;
    this.object.add(this.silhouette, this.body);
    this.object.visible = false;
  }

  showThroughRock(visible: boolean): void {
    this.silhouette.visible = visible;
  }

  moveTo(turtle: Turtle, now: number): void {
    const { x, y, z } = turtle.position;
    const firstSight = !this.object.visible;
    this.object.visible = true;
    this.dress(turtle);

    this.start.copy(this.object.position);
    this.end.set(x, y, z);
    this.startYaw = this.object.rotation.y;
    this.turnBy = shortestTurn(this.startYaw, YAW[turtle.facing]);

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

  private dress({ isAdvanced, upgrades }: Turtle): void {
    const look = JSON.stringify([isAdvanced, upgrades]);
    if (look === this.look) return;
    this.look = look;

    const carried = (["left", "right"] as const).flatMap((side) => {
      const item = upgrades[side];
      const picture = item && this.textures.pixelsOf(item);
      return picture ? carriedItem(picture, side) : [];
    });
    this.body.geometry.dispose();
    this.body.geometry = geometryOf([
      ...this.textures.turtleShape(isAdvanced),
      ...carried,
    ]);
    this.silhouette.geometry = this.body.geometry;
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
  const tile = atCorners((quad) => quad.tile);
  const color = atCorners((quad) => quad.color ?? [1, 1, 1]);
  const index = quads.flatMap((_, i) =>
    [0, 1, 2, 0, 2, 3].map((corner) => i * 4 + corner),
  );

  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(position, 3));
  geometry.setAttribute("normal", new Float32BufferAttribute(normal, 3));
  geometry.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  geometry.setAttribute("tile", new Float32BufferAttribute(tile, 3));
  geometry.setAttribute("color", new Float32BufferAttribute(color, 3));
  geometry.setIndex(index);
  return geometry;
}

function normalOf({ direction }: Quad): readonly number[] {
  const { x, y, z } = SIDES[DIRECTIONS.indexOf(direction)] as Position;
  return [x, y, z];
}
