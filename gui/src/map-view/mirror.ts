import {
  type Camera,
  HalfFloatType,
  LinearFilter,
  Matrix4,
  type Object3D,
  PerspectiveCamera,
  type Texture,
  Vector2,
  Vector3,
  Vector4,
  type WebGLRenderer,
  WebGLRenderTarget,
} from "three";
import { SEA_SURFACE } from "./water.ts";

/** What shows in the water is on this layer, which only the mirror's camera sees. */
export const MIRRORED = 2;
const SHARPNESS = 0.5;

/**
 * What the sea mirrors: the map above the water as an eye would see it that is
 * as far under the surface as the real one is above.
 */
export class Mirror {
  readonly uniforms = {
    mirrored: { value: null as Texture | null },
    toMirrored: { value: new Matrix4() },
  };
  private readonly camera = new PerspectiveCamera();
  private readonly target = new WebGLRenderTarget(1, 1, {
    type: HalfFloatType,
    minFilter: LinearFilter,
    magFilter: LinearFilter,
    samples: 4,
  });

  constructor() {
    this.camera.layers.set(MIRRORED);
    this.uniforms.mirrored.value = this.target.texture;
  }

  refresh(renderer: WebGLRenderer, scene: Object3D, eye: Camera): void {
    if (eye.position.y <= SEA_SURFACE) return;
    const { width, height } = renderer.getDrawingBufferSize(new Vector2());
    this.target.setSize(
      Math.ceil(width * SHARPNESS),
      Math.ceil(height * SHARPNESS),
    );
    const { camera } = this;
    eye.updateMatrixWorld();
    lookFromBelow(camera, eye);
    this.uniforms.toMirrored.value
      .makeScale(0.5, 0.5, 0.5)
      .setPosition(0.5, 0.5, 0.5)
      .multiply(camera.projectionMatrix)
      .multiply(camera.matrixWorldInverse);
    const { mirrored } = this.uniforms;
    mirrored.value = null; // it can't be read while it's being drawn
    renderer.setRenderTarget(this.target);
    renderer.render(scene, camera);
    renderer.setRenderTarget(null);
    mirrored.value = this.target.texture;
  }
}

/**
 * Puts a camera where the sea mirrors another one. Its picture is the other way
 * around, since a camera can't be inside out.
 */
export function lookFromBelow(below: Camera, eye: Camera): void {
  below.matrixAutoUpdate = false;
  below.matrix
    .makeTranslation(0, 2 * SEA_SURFACE, 0)
    .scale(new Vector3(1, -1, 1))
    .multiply(eye.matrixWorld)
    .scale(new Vector3(-1, 1, 1));
  below.updateMatrixWorld(true);
  below.projectionMatrix.copy(eye.projectionMatrix);
  below.projectionMatrix.elements[8] *= -1;
  cutAtSurface(below);
  below.projectionMatrixInverse.copy(below.projectionMatrix).invert();
}

/**
 * Has a camera see nothing under the sea, by leaning the nearest plane that it
 * sees. This is Eric Lengyel's way to do that without a test for each pixel.
 */
function cutAtSurface(camera: Camera): void {
  const { elements } = camera.projectionMatrix;
  const [, , , , , , , , right = 0, up = 0, deep = 0] = elements;
  const cut = new Vector4(0, 1, 0, -SEA_SURFACE);
  cut.applyMatrix4(camera.matrixWorld.clone().transpose());
  const farthest = new Vector4(
    (Math.sign(cut.x) + right) / (elements[0] ?? 1),
    (Math.sign(cut.y) + up) / (elements[5] ?? 1),
    -1,
    (1 + deep) / (elements[14] ?? 1),
  );
  cut.multiplyScalar(2 / cut.dot(farthest));
  [elements[2], elements[6]] = [cut.x, cut.y];
  [elements[10], elements[14]] = [cut.z + 1, cut.w];
}

/**
 * GLSL for water with the sky and what stands over it in it. It needs the uniforms
 * of Mirror, RIPPLES, SUN_AT, and SUNLIT.
 */
export const MIRRORING = /* glsl */ `
  uniform sampler2D mirrored;
  uniform mat4 toMirrored;

  const float STEEPNESS = 0.14;
  const vec3 WATER = vec3(0.12, 0.34, 0.68);
  const vec3 GLINT = vec3(1.0, 0.93, 0.78);

  bool isSea(vec3 place, vec3 facing) {
    return facing.y > 0.9 && abs(place.y - SEA_SURFACE) < 0.05
      && cameraPosition.y > SEA_SURFACE;
  }

  // The sea's surface over what's under it. From above it's clear, and at a flat
  // angle it's a mirror.
  vec4 mirroring(float opacity, vec3 light, vec3 place) {
    vec3 toEye = cameraPosition - place;
    float away = length(toEye);
    toEye /= away;
    vec2 lean = leanAt(place.xz) * outdoors(light, place.y) * STEEPNESS;
    vec3 up = normalize(vec3(-lean.x, 1.0, -lean.y));

    // The waves move what's mirrored up and down more than to the sides.
    vec4 at = toMirrored * vec4(place, 1.0);
    vec2 across = vec2(viewMatrix[0][0], viewMatrix[2][0]);
    vec2 ahead = normalize(toEye.xz);
    vec2 bent = vec2(-dot(lean, across) * 0.3, dot(lean, ahead)) * 0.35;
    vec3 there = texture(mirrored, clamp(at.xy / at.w + bent, 0.001, 0.999)).rgb;

    float flatness = 1.0 - max(dot(toEye, up), 0.0);
    float mirrors = 0.04 + 0.86 * pow(flatness, 3.5);
    float sun = sunAt(place, vec3(0.0, 1.0, 0.0));
    float glint = pow(max(dot(normalize(toEye + TOWARD_SUN), up), 0.0), 900.0) * sun;

    vec3 lamps = lamplight * brightness(light.x) * 0.5;
    vec3 own = WATER * (SHADE + SUNSHINE * 0.6 * sun + lamps);
    float covers = opacity * 0.6 * (1.0 - mirrors);
    float all = mirrors + covers;
    vec3 color = (there * mirrors + own * covers) / all;
    return vec4(color + GLINT * glint, min(all + glint, 1.0));
  }
`;
