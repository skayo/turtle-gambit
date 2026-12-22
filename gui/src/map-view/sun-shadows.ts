import {
  DepthTexture,
  LessEqualCompare,
  LinearFilter,
  Matrix4,
  type Object3D,
  OrthographicCamera,
  RedFormat,
  UnsignedIntType,
  Vector3,
  type WebGLRenderer,
  WebGLRenderTarget,
} from "three";
import { SEA_LEVEL } from "../world.ts";
import { TOWARD_SUN } from "./sun.ts";

/** What throws a shadow is on this layer, which no other camera sees. */
export const THROWS_SHADOW = 1;

const RIGHT = new Vector3(0, 1, 0).cross(TOWARD_SUN).normalize();
const UP = TOWARD_SUN.clone().cross(RIGHT);
const DEPTH = 400;
const FOCUS_AHEAD = 32;

/** How many blocks wide a picture of the shadows is, and how fine. */
export type Extent = { across: number; pixels: number };
const NEAR: Extent = { across: 96, pixels: 4096 };
const FAR: Extent = { across: 288, pixels: 3072 };

/**
 * Which part of the map a picture of the shadows shows. It's a square across the
 * sunlight that follows the view in steps of whole pixels, so that shadows stay
 * where they are when it moves.
 */
export class ShadowArea {
  readonly middle = new Vector3(Infinity, 0, 0);
  private readonly step: number;
  private readonly slack: number;
  private changes = -1;

  constructor({ across }: Extent) {
    this.step = across / 32;
    this.slack = across / 8;
  }

  /**
   * Takes what's in the middle of the view, and how often something that throws a
   * shadow has changed. Returns whether the picture has to be drawn again.
   */
  moveTo(focus: Vector3, changes: number): boolean {
    const across = [RIGHT, UP, TOWARD_SUN].map((axis) => focus.dot(axis));
    const isFar = across.some(
      (at, i) => Math.abs(at - this.middle.getComponent(i)) > this.slack,
    );
    if (!isFar && changes === this.changes) return false;
    this.changes = changes;
    if (isFar) {
      this.middle.fromArray(
        across.map((at) => Math.round(at / this.step) * this.step),
      );
    }
    return true;
  }
}

/** A picture of how far the sunlight gets in one area. */
class ShadowPicture {
  readonly reach: { value: DepthTexture };
  /** From a place on the map to one in the picture, and how deep it is there. */
  readonly toPicture = { value: new Matrix4() };
  private readonly area: ShadowArea;
  private readonly camera: OrthographicCamera;
  private readonly target: WebGLRenderTarget;

  constructor(extent: Extent) {
    const { across, pixels } = extent;
    const half = across / 2;
    this.area = new ShadowArea(extent);
    this.camera = new OrthographicCamera(-half, half, half, -half, 0, DEPTH);
    this.camera.layers.set(THROWS_SHADOW);
    this.camera.matrixAutoUpdate = false;
    const depthTexture = new DepthTexture(pixels, pixels, UnsignedIntType);
    depthTexture.compareFunction = LessEqualCompare;
    depthTexture.magFilter = LinearFilter;
    depthTexture.minFilter = LinearFilter;
    this.reach = { value: depthTexture };
    this.target = new WebGLRenderTarget(pixels, pixels, {
      depthTexture,
      format: RedFormat, // the least there is, since nothing looks at it
    });
  }

  refresh(
    renderer: WebGLRenderer,
    casters: Object3D,
    focus: Vector3,
    changes: number,
  ): void {
    if (!this.area.moveTo(focus, changes)) return;
    const { camera, area } = this;
    const { x, y, z } = area.middle;
    camera.matrix
      .makeBasis(RIGHT, UP, TOWARD_SUN)
      .multiply(new Matrix4().makeTranslation(x, y, z + DEPTH / 2));
    camera.updateMatrixWorld(true);
    this.toPicture.value
      .makeScale(0.5, 0.5, 0.5)
      .setPosition(0.5, 0.5, 0.5)
      .multiply(camera.projectionMatrix)
      .multiply(camera.matrixWorldInverse);
    renderer.setRenderTarget(this.target);
    renderer.render(casters, camera);
    renderer.setRenderTarget(null);
  }
}

/** The shadows that the sun throws, finer close to the middle of the view. */
export class SunShadows {
  private readonly near = new ShadowPicture(NEAR);
  private readonly far = new ShadowPicture(FAR);
  readonly uniforms = {
    nearShadows: this.near.reach,
    toNearShadows: this.near.toPicture,
    farShadows: this.far.reach,
    toFarShadows: this.far.toPicture,
  };

  /** Draws them again if the view has moved far enough, or what throws them changed. */
  refresh(
    renderer: WebGLRenderer,
    casters: Object3D,
    eye: Vector3,
    middle: Vector3,
    changes: number,
  ): void {
    const ahead = middle.clone().sub(eye).clampLength(0, FOCUS_AHEAD);
    const focus = eye.clone().add(ahead);
    focus.y = Math.max(focus.y, SEA_LEVEL); // hardly any sun gets lower
    this.near.refresh(renderer, casters, focus, changes);
    this.far.refresh(renderer, casters, focus, changes);
  }
}

const inShader = ({ x, y, z }: Vector3) =>
  `vec3(${[x, y, z].map((share) => share.toFixed(6)).join(", ")})`;

/**
 * GLSL for how much of the sun gets to a place, from 0 to 1. It needs the uniforms
 * of SunShadows. `facing` is which way the face there faces, or 0 if it's as
 * bright from any side.
 */
export const SUN_AT = /* glsl */ `
  uniform sampler2DShadow nearShadows;
  uniform sampler2DShadow farShadows;
  uniform mat4 toNearShadows;
  uniform mat4 toFarShadows;

  const vec3 TOWARD_SUN = ${inShader(TOWARD_SUN)};
  const vec3 ACROSS_SUN = ${inShader(RIGHT)};
  const vec3 OVER_SUN = ${inShader(UP)};
  const float SHADOW_DEPTH = ${DEPTH.toFixed(1)};

  // Averages nine places next to each other, and looks for each of them at the
  // depth that the face has there, so that no face throws a shadow on itself.
  float sunIn(sampler2DShadow shadows, vec3 at, float blocks, vec3 facing) {
    float pixel = 1.0 / float(textureSize(shadows, 0).x);
    float steep = max(dot(facing, TOWARD_SUN), 0.1);
    vec2 lean = vec2(dot(facing, ACROSS_SUN), dot(facing, OVER_SUN)) / steep;
    vec2 deeper = lean * blocks / SHADOW_DEPTH;
    float room = (abs(deeper.x) + abs(deeper.y)) * pixel;
    room += (facing == vec3(0.0) ? 0.3 : 0.01) / SHADOW_DEPTH;
    float sun = 0.0;
    for (int x = -1; x <= 1; x++)
      for (int y = -1; y <= 1; y++) {
        vec2 off = vec2(x, y) * 0.8 * pixel;
        float depth = at.z + dot(deeper, off) - room;
        // Past the end of the picture nothing is known to be in the way.
        sun += texture(shadows, vec3(at.xy + off, min(depth, 1.0)));
      }
    return sun / 9.0;
  }

  float sunAt(vec3 place, vec3 facing) {
    vec3 near = (toNearShadows * vec4(place, 1.0)).xyz;
    vec2 off = abs(near.xy - 0.5);
    float isFar = smoothstep(0.42, 0.49, max(off.x, off.y));
    float sun = 0.0;
    if (isFar < 1.0) sun += (1.0 - isFar) * sunIn(nearShadows, near, ${NEAR.across.toFixed(1)}, facing);
    if (isFar > 0.0) {
      vec3 far = (toFarShadows * vec4(place, 1.0)).xyz;
      bool isKnown = far.xy == clamp(far.xy, 0.005, 0.995);
      sun += isFar * (isKnown ? sunIn(farShadows, far, ${FAR.across.toFixed(1)}, facing) : 1.0);
    }
    return sun;
  }
`;
