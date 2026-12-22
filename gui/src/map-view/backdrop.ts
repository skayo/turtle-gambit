import {
  BackSide,
  type Box3,
  Color,
  Group,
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
import { PICTURE, type SheetPictures } from "./sheet-picture.ts";
import { SUN, sunUniforms } from "./sun.ts";
import { WATER_FOG } from "./water.ts";

const SKY = plain("#78a7ff");
const FOG = plain("#c0d8ff");
const DEEP_FOG = FOG.clone().multiplyScalar(0.2);
const VOID = DEEP_FOG.clone().multiplyScalar(0.8);
const FAR_SEA = plain("#3f74d4");
const UNSEEN_SEA = new Color(0.12, 0.24, 0.45);
const TWILIGHT = 16;

// The game hangs the sky 16 blocks over the camera and the void 4 blocks under
// it, and lets both fade into fog with distance.
const fragmentShader = /* glsl */ `
  uniform vec3 above;
  uniform vec3 below;
  uniform vec3 farSea;
  uniform vec3 hazeColor;
  uniform float day;
  varying vec3 vToward;

  const float SKY_ABOVE = 16.0;
  const float VOID_BELOW = 4.0;
  const float ALL_FOG_AT = 192.0;

  ${HAZE_OVER}
  ${PICTURE}
  ${SUN}

  void main() {
    vec3 toward = normalize(vToward);
    float up = toward.y;
    float away = (up > 0.0 ? SKY_ABOVE : VOID_BELOW) / max(abs(up), 0.001);
    float fog = min(away / ALL_FOG_AT, 1.0);
    vec3 plain = above + sunIn(toward) * day;
    if (up <= 0.0) {
      plain = below;
      // As far as the sea would be, if it went on past what anybody has seen.
      float toSea = max(cameraPosition.y - SEA, 0.0) / max(-up, 0.001);
      float haze = hazeOver(toward * toSea);
      plain = mix(plain, farSea, pow(haze, 0.4));
      fog = max(fog, haze);
    }
    if (isInWater) fog = up > 0.0 ? hazeOver(toward * away) : 1.0;
    vec3 shown = mix(plain, hazeColor, fog);

    // So dark a gradient shows as bands unless its pixels are roughened a little.
    float grain = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    gl_FragColor = vec4(shown + (grain - 0.5) / 255.0, 1.0);
  }
`;

const vertexShader = /* glsl */ `
  varying vec3 vToward;

  void main() {
    vToward = position;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

/**
 * What shows around the blocks: the game's sky by day above sea level, with its
 * sun and clouds, and the dark fog of its deepest levels anywhere below. Under
 * the horizon it's dark past the haze over the sea, since the sky would shine
 * through all the rock that nobody has seen.
 */
export class Backdrop {
  readonly object = new Group();
  private readonly sphere: Mesh<SphereGeometry, ShaderMaterial>;
  private readonly clouds: Clouds | undefined;
  private readonly uniforms;

  constructor(sky: PackIndex["sky"], { uniforms: pictures }: SheetPictures) {
    this.uniforms = {
      ...pictures,
      ...HAZE,
      ...sunUniforms(sky),
      above: { value: new Color() },
      below: { value: new Color() },
      farSea: { value: FAR_SEA },
      day: { value: 0 },
    };
    this.sphere = new Mesh(
      new SphereGeometry(1000, 32, 16),
      new ShaderMaterial({
        uniforms: this.uniforms,
        vertexShader,
        fragmentShader,
        side: BackSide,
        depthTest: false,
        depthWrite: false,
      }),
    );
    this.sphere.renderOrder = -1;
    this.sphere.frustumCulled = false;
    this.object.add(this.sphere);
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
