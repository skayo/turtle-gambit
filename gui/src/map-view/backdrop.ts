import {
  BackSide,
  type Box3,
  Color,
  Group,
  type IUniform,
  MathUtils,
  Mesh,
  ShaderMaterial,
  SphereGeometry,
  type Vector3,
} from "three";
import type { PackIndex } from "../pack-index.ts";
import { SEA_LEVEL } from "../world.ts";
import { Clouds } from "./clouds.ts";
import { HAZE, HAZE_OVER } from "./haze.ts";
import { LIGHTING, LIT, SUNLIT } from "./lighting.ts";
import { MIRRORED, MIRRORING } from "./mirror.ts";
import { RIPPLES } from "./ripples.ts";
import { PICTURE, type SheetPictures } from "./sheet-picture.ts";
import { SUN, sunUniforms } from "./sun.ts";
import { SUN_AT } from "./sun-shadows.ts";
import { UNSEEN_WATER, WATER_FOG } from "./water.ts";

const SKY = plain("#78a7ff");
const FOG = plain("#c0d8ff");
const DEEP_FOG = FOG.clone().multiplyScalar(0.2);
const VOID = DEEP_FOG.clone().multiplyScalar(0.8);
const UNSEEN_SEA = new Color(0.12, 0.24, 0.45);
const TWILIGHT = 16;

// The game hangs the sky 16 blocks over the camera and the void 4 blocks under
// it, and lets both fade into fog with distance.
const fragmentShader = /* glsl */ `
  uniform vec3 above;
  uniform vec3 below;
  uniform vec3 hazeColor;
  uniform float day;
  varying vec3 vToward;

  const float SKY_ABOVE = 16.0;
  const float VOID_BELOW = 4.0;
  const float ALL_FOG_AT = 192.0;

  const float OPACITY = 0.7;
  const vec3 UNDER_SEA = vec3(${UNSEEN_WATER.join(", ")});

  ${HAZE_OVER}
  ${PICTURE}
  ${LIT}
  ${SUN_AT}
  ${RIPPLES}
  ${SUNLIT}
  ${MIRRORING}
  ${SUN}

  // The sea as the known part of it looks, so that nobody can tell where that ends.
  vec3 seaIn(vec3 toward) {
    vec3 toSea = toward * (cameraPosition.y - SEA_SURFACE) / max(-toward.y, 0.0001);
    vec4 water = mirroring(OPACITY, vec3(0.0, 1.0, 0.0), cameraPosition + toSea);
    vec3 near = mix(UNDER_SEA, water.rgb, water.a);
    return mix(near, hazeColor, hazeOver(toSea));
  }

  vec3 skyOrVoidIn(vec3 toward) {
    bool isSky = toward.y > 0.0;
    float steepness = max(abs(toward.y), 0.001);
    float fog = min((isSky ? SKY_ABOVE : VOID_BELOW) / steepness / ALL_FOG_AT, 1.0);
    if (isInWater) {
      float toSurface = max(SEA_SURFACE - cameraPosition.y, 0.0) / steepness;
      fog = isSky ? hazeOver(toward * toSurface) : 1.0;
    }
    vec3 plain = isSky ? above + sunIn(toward) * day : below;
    return mix(plain, hazeColor, fog);
  }

  void main() {
    vec3 toward = normalize(vToward);
    bool isOverSea = cameraPosition.y > SEA_SURFACE && !isInWater;
    vec3 shown = isOverSea && toward.y < 0.0 ? seaIn(toward) : skyOrVoidIn(toward);

    // So dark a gradient shows as bands unless its pixels are roughened a little.
    float grain = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    gl_FragColor = vec4(shown + (grain - 0.5) / 255.0, 1.0);
  }
`;

const vertexShader = /* glsl */ `
  varying vec3 vToward;

  void main() {
    vToward = position;
    // As far from every camera, also from the one for what the sea mirrors.
    gl_Position = projectionMatrix * vec4(mat3(viewMatrix) * position, 1.0);
    gl_Position.z = 0.0; // or the mirror cuts it off along with the sea
  }
`;

/**
 * What shows around the blocks: the game's sky by day above sea level, with its
 * sun and clouds, and the dark fog of its deepest levels anywhere below. Under
 * the horizon it's the sea from above, and dark from below, since the sky would
 * shine through all the rock that nobody has seen.
 */
export class Backdrop {
  readonly object = new Group();
  private readonly sphere: Mesh<SphereGeometry, ShaderMaterial>;
  private readonly clouds: Clouds | undefined;
  private readonly uniforms;

  /** `outdoors` holds the uniforms of SunShadows, Mirror, and Ripples. */
  constructor(
    sky: PackIndex["sky"],
    { uniforms: pictures }: SheetPictures,
    outdoors: Record<string, IUniform>,
  ) {
    this.uniforms = {
      ...pictures,
      ...HAZE,
      ...sunUniforms(sky),
      above: { value: new Color() },
      below: { value: new Color() },
      day: { value: 0 },
    };
    const material = new ShaderMaterial({
      uniforms: { ...LIGHTING, ...outdoors, ...this.uniforms },
      vertexShader,
      fragmentShader,
      side: BackSide,
      depthTest: false,
      depthWrite: false,
    });
    this.sphere = new Mesh(new SphereGeometry(1000, 32, 16), material);
    this.sphere.renderOrder = -1;
    this.sphere.frustumCulled = false;
    this.object.add(this.sphere);
    this.sphere.layers.enable(MIRRORED);
    if (sky) {
      this.clouds = new Clouds(sky.clouds);
      this.object.add(this.clouds.object);
    }
  }

  /** Shows it to an eye at a moment, with nothing between that and the map. */
  surround(eye: Vector3, now: number, map: Box3, isInWater: boolean): void {
    this.sphere.position.copy(eye);
    const light = MathUtils.smoothstep(eye.y, SEA_LEVEL - TWILIGHT, SEA_LEVEL);
    const { above, below, hazeColor, haziness, day } = this.uniforms;
    this.uniforms.isInWater.value = isInWater;
    above.value.lerpColors(DEEP_FOG, SKY, light);
    below.value.lerpColors(VOID, UNSEEN_SEA, light);
    if (isInWater) hazeColor.value.copy(WATER_FOG);
    else hazeColor.value.lerpColors(DEEP_FOG, FOG, light);
    haziness.value = light;
    day.value = light;
    this.clouds?.surround(eye, now, isInWater ? 0 : light, map);
  }
}

function plain(color: string): Color {
  return new Color(color).convertLinearToSRGB();
}
