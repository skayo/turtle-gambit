import {
  BackSide,
  Color,
  MathUtils,
  Mesh,
  ShaderMaterial,
  SphereGeometry,
  type Vector3,
} from "three";
import { SEA_LEVEL } from "../world.ts";

const SKY = plain("#78a7ff");
const FOG = plain("#c0d8ff");
const DEEP_FOG = FOG.clone().multiplyScalar(0.2);
const VOID = DEEP_FOG.clone().multiplyScalar(0.8);
const TWILIGHT = 16;

// The game hangs the sky 16 blocks over the camera and the void 4 blocks under
// it, and lets both fade into fog with distance.
const fragmentShader = /* glsl */ `
  uniform vec3 above;
  uniform vec3 fog;
  uniform vec3 below;
  varying vec3 vToward;

  const float SKY_ABOVE = 16.0;
  const float VOID_BELOW = 4.0;
  const float ALL_FOG_AT = 192.0;

  void main() {
    float up = normalize(vToward).y;
    float away = (up > 0.0 ? SKY_ABOVE : VOID_BELOW) / max(abs(up), 0.001);
    vec3 plain = up > 0.0 ? above : below;
    vec3 shown = mix(plain, fog, min(away / ALL_FOG_AT, 1.0));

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
 * What shows behind the blocks: the game's sky by day above sea level, and the
 * dark fog of its deepest levels anywhere below. Under the horizon it's always
 * dark, since the sky would shine through all the rock that nobody has seen.
 */
export class Backdrop {
  readonly object: Mesh<SphereGeometry, ShaderMaterial>;

  private readonly uniforms = {
    above: { value: new Color() },
    fog: { value: new Color() },
    below: { value: VOID },
  };

  constructor() {
    const { uniforms } = this;
    this.object = new Mesh(
      new SphereGeometry(1000, 32, 16),
      new ShaderMaterial({
        uniforms,
        vertexShader,
        fragmentShader,
        side: BackSide,
        depthTest: false,
        depthWrite: false,
      }),
    );
    this.object.renderOrder = -1;
    this.object.frustumCulled = false;
  }

  surround(eye: Vector3): void {
    this.object.position.copy(eye);
    const day = MathUtils.smoothstep(eye.y, SEA_LEVEL - TWILIGHT, SEA_LEVEL);
    const { above, fog } = this.uniforms;
    above.value.lerpColors(DEEP_FOG, SKY, day);
    fog.value.lerpColors(DEEP_FOG, FOG, day);
  }
}

function plain(color: string): Color {
  return new Color(color).convertLinearToSRGB();
}
