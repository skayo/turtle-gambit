import {
  BoxGeometry,
  Color,
  InstancedBufferAttribute,
  InstancedBufferGeometry,
  Mesh,
  ShaderMaterial,
  Vector3,
} from "three";
import { keyOf, type Position, SIDES } from "../world.ts";
import { colorOf, isPlainRock } from "./block-colors.ts";
import { progressOf } from "./motion.ts";

export const VIEWS = ["smallCubes", "cutAway", "solid", "ore"] as const;
export type View = (typeof VIEWS)[number];

const FIRST_CAPACITY = 4096;
const SWITCH_MS = 250;

const PER_BLOCK = ["cell", "color", "plainRock", "openSides"] as const;
type PerBlock = (typeof PER_BLOCK)[number];

const glslSides = SIDES.map(({ x, y, z }) => `vec3(${x}, ${y}, ${z})`).join();
const glslViews = VIEWS.map((view, i) => `const int ${view} = ${i};`).join(" ");

// A block is in the way if it would hide a tunnel or the turtle: none of its
// open sides faces the viewer, or it's above the turtle or in front of it. Each
// view draws those blocks at its own size. Rock with no open side is never
// drawn, since it's inside rock.
const vertexShader = /* glsl */ `
  attribute vec3 cell;
  attribute vec3 color;
  attribute float plainRock;
  attribute float openSides;
  uniform vec3 turtle;
  uniform vec3 eye;
  uniform int view;
  uniform int lastView;
  uniform float switched;
  varying vec3 vColor;
  varying vec2 vFace;

  ${glslViews}
  const vec3 SIDES[6] = vec3[6](${glslSides});

  float facingViewer() {
    vec3 toEye = normalize(eye - cell);
    float facing = -1.0;
    for (int i = 0; i < 6; i++) {
      bool open = (int(openSides) >> i & 1) == 1;
      if (open) facing = max(facing, dot(SIDES[i], toEye));
    }
    return facing;
  }

  float sizeIn(int shown, vec3 fromTurtle) {
    bool rock = plainRock > 0.5;
    if (rock && openSides < 0.5) return 0.0;
    if (rock && shown == ore) return 0.14;
    if (shown == solid) return 1.0;

    vec3 sight = normalize(eye - turtle);
    float toward = dot(fromTurtle, sight);
    float aside = length(fromTurtle - toward * sight);

    float turnedAway = 1.0 - smoothstep(-0.12, 0.12, facingViewer());
    float overhead = smoothstep(0.3, 0.8, fromTurtle.y);
    float inFront = smoothstep(0.15, 0.6, toward) * (1.0 - smoothstep(1.1, 2.4, aside));
    float inTheWay = shown == ore ? inFront : max(max(turnedAway, overhead), inFront);
    if (shown == cutAway) return 1.0 - inTheWay;

    float beside = 1.0 - smoothstep(1.05, 1.6, length(fromTurtle));
    float covering = step(0.4, toward) * (1.0 - smoothstep(0.55, 1.0, aside));
    float small = mix(rock ? 0.28 : 0.42, 0.55, beside);
    return mix(1.0, mix(small, 0.2, covering), inTheWay);
  }

  void main() {
    vec3 fromTurtle = cell - turtle;
    float size = mix(sizeIn(lastView, fromTurtle), sizeIn(view, fromTurtle), switched);

    float light = normal.y > 0.5 ? 1.0
      : normal.y < -0.5 ? 0.55
      : abs(normal.z) > 0.5 ? 0.84
      : 0.7;
    float fadeWithDepth = plainRock * clamp(-fromTurtle.y * 0.16, 0.0, 0.6);
    vColor = mix(color * light, vec3(1.0), fadeWithDepth);
    vFace = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position * size + cell, 1.0);
  }
`;

const fragmentShader = /* glsl */ `
  varying vec3 vColor;
  varying vec2 vFace;

  void main() {
    vec2 pixel = fwidth(vFace);
    vec2 lines = 1.0 - smoothstep(vec2(0.0), pixel * 1.5, min(vFace, 1.0 - vFace));
    float tooSmallToOutline = smoothstep(0.08, 0.25, max(pixel.x, pixel.y));
    float outline = max(lines.x, lines.y) * (1.0 - tooSmallToOutline);
    gl_FragColor = vec4(mix(vColor, vec3(1.0), 0.22 * outline), 1.0);
  }
`;

/** The blocks on the map, one cube each. */
export class BlockCubes {
  readonly object: Mesh<InstancedBufferGeometry, ShaderMaterial>;

  private readonly slots = new Map<string, number>();
  private readonly positions: Position[] = [];
  private readonly uniforms = {
    turtle: { value: new Vector3() },
    eye: { value: new Vector3() },
    view: { value: 0 },
    lastView: { value: 0 },
    switched: { value: 1 },
  };
  private switchedAt = Number.NEGATIVE_INFINITY;

  constructor() {
    const material = new ShaderMaterial({
      uniforms: this.uniforms,
      vertexShader,
      fragmentShader,
    });
    this.object = new Mesh(cubesFor(FIRST_CAPACITY), material);
    this.object.frustumCulled = false;
  }

  draw(position: Position, block: string): void {
    const slot = this.slotFor(position);
    const { x, y, z } = this.object.position;
    this.write("cell", slot, [position.x - x, position.y - y, position.z - z]);
    const { r, g, b } = new Color(colorOf(block)).convertLinearToSRGB();
    this.write("color", slot, [r * 255, g * 255, b * 255]);
    this.write("plainRock", slot, [isPlainRock(block) ? 1 : 0]);
  }

  erase(position: Position): void {
    const key = keyOf(position);
    const slot = this.slots.get(key);
    if (slot === undefined) return;
    this.slots.delete(key);

    const last = this.positions.pop();
    const lastSlot = this.positions.length;
    if (last && slot !== lastSlot) {
      this.positions[slot] = last;
      this.slots.set(keyOf(last), slot);
      for (const name of PER_BLOCK) {
        const attribute = this.attribute(name);
        attribute.copyAt(slot, attribute, lastSlot);
        markChanged(attribute, slot);
      }
    }
    this.geometry.instanceCount = lastSlot;
  }

  setOpenSides(position: Position, openSides: number): void {
    const slot = this.slots.get(keyOf(position));
    if (slot !== undefined) this.write("openSides", slot, [openSides]);
  }

  keepInView(turtle: Vector3, eye: Vector3): void {
    this.uniforms.turtle.value.copy(turtle).sub(this.object.position);
    this.uniforms.eye.value.copy(eye).sub(this.object.position);
  }

  show(view: View, now: number): void {
    this.uniforms.lastView.value = this.uniforms.view.value;
    this.uniforms.view.value = VIEWS.indexOf(view);
    this.switchedAt = now;
  }

  /** Returns whether the blocks are still changing size. */
  advance(now: number): boolean {
    const progress = progressOf(this.switchedAt, SWITCH_MS, now);
    this.uniforms.switched.value = 1 - (1 - progress) ** 3;
    return progress < 1;
  }

  private slotFor(position: Position): number {
    const key = keyOf(position);
    const taken = this.slots.get(key);
    if (taken !== undefined) return taken;

    const slot = this.positions.length;
    // Far from 0, 0 the GPU's 32 bit numbers get too coarse, so each cube is
    // placed relative to the first block, and three.js adds the rest.
    if (slot === 0) {
      this.object.position.set(position.x, position.y, position.z);
    }
    if (slot === this.attribute("cell").count) this.grow();
    this.slots.set(key, slot);
    this.positions.push(position);
    this.geometry.instanceCount = slot + 1;
    return slot;
  }

  private grow(): void {
    const full = this.geometry;
    this.object.geometry = cubesFor(this.attribute("cell").count * 2);
    for (const name of PER_BLOCK) {
      this.attribute(name).array.set(full.getAttribute(name).array);
    }
    full.dispose();
  }

  private write(name: PerBlock, slot: number, values: number[]): void {
    const attribute = this.attribute(name);
    attribute.array.set(values, slot * attribute.itemSize);
    markChanged(attribute, slot);
  }

  private attribute(name: PerBlock): InstancedBufferAttribute {
    return this.geometry.getAttribute(name) as InstancedBufferAttribute;
  }

  private get geometry(): InstancedBufferGeometry {
    return this.object.geometry;
  }
}

function markChanged(attribute: InstancedBufferAttribute, slot: number): void {
  attribute.addUpdateRange(slot * attribute.itemSize, attribute.itemSize);
  attribute.needsUpdate = true;
}

function cubesFor(capacity: number): InstancedBufferGeometry {
  const perBlock: Record<PerBlock, InstancedBufferAttribute> = {
    cell: new InstancedBufferAttribute(new Float32Array(capacity * 3), 3),
    color: new InstancedBufferAttribute(new Uint8Array(capacity * 3), 3, true),
    plainRock: new InstancedBufferAttribute(new Uint8Array(capacity), 1),
    openSides: new InstancedBufferAttribute(new Uint8Array(capacity), 1),
  };
  const cube = new BoxGeometry();
  const cubes = new InstancedBufferGeometry();
  cubes.setIndex(cube.index);
  for (const name of ["position", "normal", "uv"]) {
    cubes.setAttribute(name, cube.getAttribute(name));
  }
  for (const name of PER_BLOCK) cubes.setAttribute(name, perBlock[name]);
  cubes.instanceCount = 0;
  return cubes;
}
