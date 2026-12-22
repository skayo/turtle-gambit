import {
  BufferGeometry,
  Float32BufferAttribute,
  type Frustum,
  Group,
  MathUtils,
  Mesh,
  ShaderMaterial,
  type ShaderMaterialParameters,
  Sphere,
  Vector2,
  Vector3,
} from "three";
import { type Quad, sideOf } from "../shape.ts";
import type { Textures } from "../textures.ts";
import type { Turtle } from "../turtle.ts";
import type { Facing, Position } from "../world.ts";
import { ORDER } from "./draw-order.ts";
import { MOST_LIGHT } from "./light-kinds.ts";
import { LIGHTING, LIT } from "./lighting.ts";
import { MIRRORED } from "./mirror.ts";
import { progressOf } from "./motion.ts";
import type { Light } from "./seen-light.ts";
import { PICTURE, type SheetPictures, tileAsVec4 } from "./sheet-picture.ts";
import { AROUND_HIDDEN, MARKS_HIDDEN, MARKS_IN_SIGHT } from "./turtle-mark.ts";

const MOVE_MS = 400;
const GLOW_PX = 2;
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
  varying float vHeight;
  // Or a pixel on an edge could show what's beside the face's piece of the picture.
  centroid varying vec2 vAt;

  // The game lights what moves with two lamps overhead, and not by its sides.
  const vec3 LAMP = normalize(vec3(0.2, 1.0, -0.7));
  const vec3 OTHER_LAMP = normalize(vec3(-0.2, 1.0, 0.7));

  void main() {
    vec3 facing = normalize(mat3(modelMatrix) * normal);
    float lamps = max(dot(facing, LAMP), 0.0) + max(dot(facing, OTHER_LAMP), 0.0);
    vTile = tile;
    vColor = color * min(0.4 + 0.6 * lamps, 1.0);
    vAt = uv;
    vHeight = (modelMatrix * vec4(position, 1.0)).y;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    gl_Position.z = mix(-gl_Position.w, gl_Position.z, DEPTH);
  }
`;

const fragmentShader = /* glsl */ `
  uniform vec3 light;
  flat varying vec4 vTile;
  varying vec3 vColor;
  varying float vHeight;
  centroid varying vec2 vAt;

  ${PICTURE}
  ${LIT}

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (shown.a < 0.5) discard;
    gl_FragColor = vec4(lit(shown.rgb * vColor, light, vHeight), OPACITY);
  }
`;

const IN_SIGHT = { DEPTH: "1.0", OPACITY: "1.0" };
// Pressed flat against the view, so that it's in front of every block, while its
// near side still hides its far one.
const HIDDEN = { DEPTH: "0.05", OPACITY: "0.65" };

// Moves every corner away from the turtle's middle on the screen, and not in the
// world, so that the line is as wide from any distance.
const glowVertexShader = /* glsl */ `
  uniform vec2 size;

  void main() {
    mat4 toScreen = projectionMatrix * modelViewMatrix;
    vec4 middle = toScreen * vec4(0.0, 0.0, 0.0, 1.0);
    vec4 corner = toScreen * vec4(position, 1.0);
    vec2 away = (corner.xy / corner.w - middle.xy / middle.w) * size;
    vec2 pixel = 2.0 / size;
    corner.xy += normalize(away) * ${GLOW_PX.toFixed(1)} * pixel * corner.w;
    gl_Position = corner;
  }
`;

const glowFragmentShader = /* glsl */ `
  void main() {
    gl_FragColor = vec4(1.0);
  }
`;

/**
 * The turtle on the map, as the mod draws it, with what it carries. It shows
 * faintly through whatever hides it, and can have a line around that, like the one
 * that the game draws around a glowing player.
 */
export class TurtleFigure {
  readonly object = new Group();

  private readonly textures: Textures;
  private readonly line: Mesh<BufferGeometry, ShaderMaterial>;
  private readonly layers: readonly Mesh<BufferGeometry, ShaderMaterial>[];
  private look = "";
  private moving: readonly number[] = [];
  /** As the corner of a block has it in `Faces`. */
  readonly light = new Vector3(0, 1, 0);
  private readonly start = new Vector3();
  private readonly end = new Vector3();
  private progress = 1;
  private facing: Facing | undefined;
  private startYaw = 0;
  private turnBy = 0;
  private startedAt = Number.NEGATIVE_INFINITY;

  constructor(textures: Textures, { uniforms }: SheetPictures) {
    this.textures = textures;
    const picture = {
      uniforms: { ...uniforms, ...LIGHTING, light: { value: this.light } },
      vertexShader,
      fragmentShader,
    };
    const size = { value: new Vector2() };
    const inSight = layerOf({
      ...picture,
      defines: IN_SIGHT,
      ...MARKS_IN_SIGHT,
    });
    inSight.layers.enable(MIRRORED);
    const hidden = layerOf({ ...picture, defines: HIDDEN, ...MARKS_HIDDEN });
    this.line = layerOf({
      uniforms: { size },
      vertexShader: glowVertexShader,
      fragmentShader: glowFragmentShader,
      ...AROUND_HIDDEN,
    });
    this.line.onBeforeRender = (renderer) => renderer.getSize(size.value);
    this.layers = [inSight, hidden, this.line];
    this.layers.forEach((layer, i) => {
      layer.renderOrder = ORDER.turtles + i;
    });
    this.object.add(...this.layers);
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

  glow(isOn: boolean): void {
    this.line.visible = isOn;
  }

  /** Returns whether the turtle is still on its way. */
  advance(now: number): boolean {
    const progress = progressOf(this.startedAt, MOVE_MS, now);
    this.progress = progress;
    this.object.position.lerpVectors(this.start, this.end, progress);
    this.object.rotation.y = this.startYaw + this.turnBy * progress;
    return progress < 1;
  }

  /** Takes the light of where it stands, or some of both places on its way. */
  takeLight(lightAt: (place: Position) => Light): void {
    const [from, to] = [this.start, this.end].map((place) => {
      const { lamps, sky, water } = lightAt(place);
      return new Vector3(lamps / MOST_LIGHT, sky / MOST_LIGHT, water);
    }) as [Vector3, Vector3];
    this.light.lerpVectors(from, to, this.progress);
  }

  /** Whether it's in view, or may come into view with the move it's making. */
  isNear(view: Frustum): boolean {
    return view.intersectsSphere(new Sphere(this.object.position, REACH));
  }

  /** The animations on what it carries, if it's in view. */
  movingIn(view: Frustum): readonly number[] {
    const isInView = this.layers.some((layer) => view.intersectsObject(layer));
    return isInView ? this.moving : [];
  }

  private dress(turtle: Turtle): void {
    const look = JSON.stringify([turtle.isAdvanced, turtle.upgrades]);
    if (look === this.look) return;
    this.look = look;
    const quads = this.textures.turtleOf(turtle);
    const geometry = geometryOf(quads);
    for (const layer of this.layers) {
      layer.geometry.dispose();
      layer.geometry = geometry;
    }
    this.moving = quads.flatMap(({ tile: [, , , , moving] }) => moving ?? []);
  }
}

function layerOf(
  material: ShaderMaterialParameters,
): Mesh<BufferGeometry, ShaderMaterial> {
  return new Mesh(new BufferGeometry(), new ShaderMaterial(material));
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
