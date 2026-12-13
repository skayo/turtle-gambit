import {
  BoxGeometry,
  Color,
  InstancedBufferAttribute,
  InstancedBufferGeometry,
  LinearMipmapLinearFilter,
  Mesh,
  NearestFilter,
  type PerspectiveCamera,
  Scene,
  ShaderMaterial,
  Texture,
  Vector2,
  Vector3,
  type WebGLRenderer,
  WebGLRenderTarget,
} from "three";
import { GROUND_PALE } from "../pale.ts";
import type { Textures } from "../textures.ts";
import { DOWN, keyOf, type Position, SIDES, UP } from "../world.ts";
import { progressOf } from "./motion.ts";

export const VIEWS = ["smallCubes", "cutAway", "solid", "ore"] as const;
export type View = (typeof VIEWS)[number];

const FIRST_CAPACITY = 4096;
const SWITCH_MS = 250;

const NONE = -1;

const PER_BLOCK = ["cell", "tiles", "color", "ground", "openSides"] as const;
type PerBlock = (typeof PER_BLOCK)[number];

const glslSides = SIDES.map(({ x, y, z }) => `vec3(${x}, ${y}, ${z})`).join();
const glslViews = VIEWS.map((view, i) => `const int ${view} = ${i};`).join(" ");

// A block is in the way if it would hide a tunnel or the turtle. Ceilings hide a
// tunnel, and so do walls turned away from the viewer, but a floor is what shows
// where a tunnel runs. Each view draws the blocks in the way at its own size.
// Ground with no open side is never drawn, since it's inside the ground.
const vertexShader = /* glsl */ `
  attribute vec3 cell;
  attribute vec3 tiles;
  attribute vec3 color;
  attribute float ground;
  attribute float openSides;
  uniform vec3 turtle;
  uniform vec3 eye;
  uniform int view;
  uniform int lastView;
  uniform float switched;
  flat varying int vSlot;
  flat varying float vTile;
  flat varying float vPale;
  flat varying float vLight;
  varying vec3 vColor;
  varying vec2 vFace;

  const float GROUND_PALE = ${GROUND_PALE};
  const float SMALL = 0.36;
  const float NEAR_TURTLE = 5.0;
  const float FAR_FROM_TURTLE = 8.0;
  const int UP = ${SIDES.indexOf(UP)};
  const int DOWN = ${SIDES.indexOf(DOWN)};
  ${glslViews}
  const vec3 SIDES[6] = vec3[6](${glslSides});

  bool isOpen(int side) {
    return (int(openSides) >> side & 1) == 1;
  }

  float hidingTunnel() {
    bool isFloor = isOpen(UP);
    bool isCeiling = isOpen(DOWN);
    if (isFloor) return 0.0;
    if (isCeiling) return 1.0;

    vec3 toEye = normalize(eye - cell);
    float facingViewer = -1.0;
    for (int i = 0; i < 6; i++) {
      if (isOpen(i)) facingViewer = max(facingViewer, dot(SIDES[i], toEye));
    }
    return 1.0 - smoothstep(-0.12, 0.12, facingViewer);
  }

  float hidingTurtle(vec3 fromTurtle) {
    vec3 sight = normalize(eye - turtle);
    float toward = dot(fromTurtle, sight);
    float aside = length(fromTurtle - toward * sight);
    float aboveItsFeet = smoothstep(-0.8, -0.3, fromTurtle.y);
    return smoothstep(0.15, 0.6, toward) * (1.0 - smoothstep(1.2, 1.8, aside))
      * aboveItsFeet;
  }

  float sizeIn(int shown, vec3 fromTurtle) {
    bool isGround = ground > 0.5;
    if (isGround && openSides < 0.5) return 0.0;
    if (isGround && shown == ore) return 0.14;
    if (shown == solid) return 1.0;

    float inFront = hidingTurtle(fromTurtle);
    if (shown == ore) return mix(1.0, SMALL, inFront);

    float inTheWay = max(hidingTunnel(), inFront);
    if (shown == cutAway) return 1.0 - inTheWay;

    float far = smoothstep(NEAR_TURTLE, FAR_FROM_TURTLE, length(fromTurtle));
    float small = isGround ? SMALL * (1.0 - far) : SMALL;
    return mix(1.0, small, inTheWay);
  }

  void main() {
    vec3 fromTurtle = cell - turtle;
    float size = mix(sizeIn(lastView, fromTurtle), sizeIn(view, fromTurtle), switched);

    vLight = normal.y > 0.5 ? 1.0
      : normal.y < -0.5 ? 0.55
      : abs(normal.z) > 0.5 ? 0.84
      : 0.7;
    float fadeWithDepth = clamp(-fromTurtle.y * 0.16, 0.0, 0.6);
    vPale = ground * mix(GROUND_PALE, 1.0, fadeWithDepth);
    vTile = normal.y > 0.5 ? tiles.x : normal.y < -0.5 ? tiles.z : tiles.y;
    vSlot = gl_InstanceID;
    vColor = color;
    vFace = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position * size + cell, 1.0);
  }
`;

const fragmentShader = /* glsl */ `
  uniform sampler2D sheet;
  uniform float tilesAcross;
  uniform int pointedAt;
  flat varying int vSlot;
  flat varying float vTile;
  flat varying float vPale;
  flat varying float vLight;
  varying vec3 vColor;
  varying vec2 vFace;

  vec3 picture() {
    vec2 moved = max(abs(dFdx(vFace)), abs(dFdy(vFace))) * 16.0;
    float level = clamp(log2(max(moved.x, moved.y)), 0.0, 4.0);
    // Stays half a pixel inside the tile, so its neighbors never bleed in.
    float margin = 0.5 / float(16 >> int(ceil(level)));
    vec2 inside = clamp(vec2(vFace.x, 1.0 - vFace.y), margin, 1.0 - margin);
    vec2 tile = vec2(mod(vTile, tilesAcross), floor(vTile / tilesAcross));
    return textureLod(sheet, (tile + inside) / tilesAcross, level).rgb;
  }

  float outline(float width) {
    vec2 pixel = fwidth(vFace);
    vec2 lines = 1.0 - smoothstep(vec2(0.0), pixel * width, min(vFace, 1.0 - vFace));
    float tooSmallToOutline = smoothstep(0.08, 0.25, max(pixel.x, pixel.y));
    return max(lines.x, lines.y) * (1.0 - tooSmallToOutline);
  }

  void main() {
    vec3 shown = mix(picture() * vColor, vec3(1.0), vPale) * vLight;
    shown = vSlot == pointedAt
      ? mix(shown, vec3(0.0), outline(4.0))
      : mix(shown, vec3(1.0), 0.22 * outline(1.5));
    gl_FragColor = vec4(shown, 1.0);
  }
`;

const slotShader = /* glsl */ `
  flat varying int vSlot;

  void main() {
    ivec3 bytes = ivec3(vSlot, vSlot >> 8, vSlot >> 16) & 255;
    gl_FragColor = vec4(vec3(bytes) / 255.0, 1.0);
  }
`;

/** The blocks on the map, one cube each. */
export class BlockCubes {
  readonly object: Mesh<InstancedBufferGeometry, ShaderMaterial>;

  private readonly lookOf: Textures["lookOf"];
  private readonly slotScene = new Scene();
  private readonly slotMesh: Mesh<InstancedBufferGeometry, ShaderMaterial>;
  private readonly onePixel = new WebGLRenderTarget(1, 1);
  private readonly slots = new Map<string, number>();
  private readonly positions: Position[] = [];
  private readonly uniforms = {
    turtle: { value: new Vector3() },
    eye: { value: new Vector3() },
    view: { value: 0 },
    lastView: { value: 0 },
    switched: { value: 1 },
    sheet: { value: new Texture() },
    tilesAcross: { value: 1 },
    pointedAt: { value: NONE },
  };
  private switchedAt = Number.NEGATIVE_INFINITY;

  constructor(
    textures: Pick<Textures, "blockSheet" | "tilesAcross" | "lookOf">,
  ) {
    this.lookOf = (block) => textures.lookOf(block);
    this.uniforms.sheet.value = sheetTexture(textures.blockSheet);
    this.uniforms.tilesAcross.value = textures.tilesAcross;

    const { uniforms } = this;
    const geometry = cubesFor(FIRST_CAPACITY);
    this.object = new Mesh(
      geometry,
      new ShaderMaterial({ uniforms, vertexShader, fragmentShader }),
    );
    this.slotMesh = new Mesh(
      geometry,
      new ShaderMaterial({
        uniforms,
        vertexShader,
        fragmentShader: slotShader,
      }),
    );
    this.slotScene.add(this.slotMesh);
    for (const mesh of [this.object, this.slotMesh]) mesh.frustumCulled = false;
  }

  draw(position: Position, block: string): void {
    const slot = this.slotFor(position);
    const { x, y, z } = this.object.position;
    this.write("cell", slot, [position.x - x, position.y - y, position.z - z]);
    const { tiles, color, isGround } = this.lookOf(block);
    const { r, g, b } = new Color(color).convertLinearToSRGB();
    this.write("tiles", slot, tiles);
    this.write("color", slot, [r * 255, g * 255, b * 255]);
    this.write("ground", slot, [isGround ? 1 : 0]);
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

  /**
   * The block drawn at a point on the screen. It draws that one pixel again with
   * each block in a color of its own, so it always agrees with what's on screen.
   */
  async blockAt(
    { x, y }: { x: number; y: number },
    camera: PerspectiveCamera,
    renderer: WebGLRenderer,
  ): Promise<Position | undefined> {
    const { width, height } = renderer.getSize(new Vector2());
    this.slotMesh.geometry = this.geometry;
    this.slotMesh.position.copy(this.object.position);

    camera.setViewOffset(width, height, x, y, 1, 1);
    renderer.setRenderTarget(this.onePixel);
    renderer.render(this.slotScene, camera);
    renderer.setRenderTarget(null);
    camera.clearViewOffset();

    const pixel = new Uint8Array(4);
    const { onePixel } = this;
    await renderer.readRenderTargetPixelsAsync(onePixel, 0, 0, 1, 1, pixel);
    const [low = 0, middle = 0, high = 0] = pixel;
    return this.positions[low | (middle << 8) | (high << 16)];
  }

  outline(position: Position | undefined): void {
    const slot = position && this.slots.get(keyOf(position));
    this.uniforms.pointedAt.value = slot ?? NONE;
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

  private write(name: PerBlock, slot: number, values: readonly number[]): void {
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

function sheetTexture(levels: readonly ImageBitmap[]): Texture {
  const texture = new Texture(levels[0]);
  // three.js takes any kind of picture here, but its types name only canvases.
  texture.mipmaps = levels as unknown as HTMLCanvasElement[];
  texture.generateMipmaps = false;
  texture.magFilter = NearestFilter;
  texture.minFilter = LinearMipmapLinearFilter;
  texture.flipY = false;
  texture.needsUpdate = levels.length > 0;
  return texture;
}

function markChanged(attribute: InstancedBufferAttribute, slot: number): void {
  attribute.addUpdateRange(slot * attribute.itemSize, attribute.itemSize);
  attribute.needsUpdate = true;
}

function cubesFor(capacity: number): InstancedBufferGeometry {
  const perBlock: Record<PerBlock, InstancedBufferAttribute> = {
    cell: new InstancedBufferAttribute(new Float32Array(capacity * 3), 3),
    tiles: new InstancedBufferAttribute(new Float32Array(capacity * 3), 3),
    color: new InstancedBufferAttribute(new Uint8Array(capacity * 3), 3, true),
    ground: new InstancedBufferAttribute(new Uint8Array(capacity), 1),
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
