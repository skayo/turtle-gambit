import {
  BufferGeometry,
  type Camera,
  CustomBlending,
  Float32BufferAttribute,
  HalfFloatType,
  LinearFilter,
  Mesh,
  type Object3D,
  OneFactor,
  OneMinusDstColorFactor,
  ShaderMaterial,
  type ShaderMaterialParameters,
  type Texture,
  Vector2,
  type WebGLRenderer,
  WebGLRenderTarget,
} from "three";
import { ORDER } from "./draw-order.ts";
import { BESIDE_TURTLES } from "./turtle-mark.ts";

/** What gives light, and what hides that, is on this layer for the glow's camera. */
export const GLOWS = 3;
const SHARPNESS = 1 / 4;
const HALVINGS = 5;

const wholeWindow = /* glsl */ `
  varying vec2 vAt;

  void main() {
    vAt = position.xy * 0.5 + 0.5;
    gl_Position = vec4(position.xy, 0.0, 1.0);
  }
`;

// Each takes what's around a pixel, so that the light spreads a little farther
// with every step.
const halveShader = /* glsl */ `
  uniform sampler2D from;
  varying vec2 vAt;

  void main() {
    vec2 pixel = 1.0 / vec2(textureSize(from, 0));
    vec3 sum = texture(from, vAt).rgb * 4.0;
    for (int x = -1; x <= 1; x += 2)
      for (int y = -1; y <= 1; y += 2)
        sum += texture(from, vAt + vec2(x, y) * pixel).rgb;
    gl_FragColor = vec4(sum / 8.0, 1.0);
  }
`;
const spreadShader = /* glsl */ `
  uniform sampler2D from;
  uniform sampler2D finer;
  varying vec2 vAt;

  void main() {
    vec2 pixel = 1.0 / vec2(textureSize(from, 0));
    vec3 sum = vec3(0.0);
    for (int x = -1; x <= 1; x++)
      for (int y = -1; y <= 1; y++)
        sum += texture(from, vAt + vec2(x, y) * pixel).rgb * float((2 - abs(x)) * (2 - abs(y)));
    gl_FragColor = vec4(sum / 16.0 + texture(finer, vAt).rgb * 0.7, 1.0);
  }
`;
const shownShader = /* glsl */ `
  uniform sampler2D from;
  varying vec2 vAt;

  const float STRENGTH = 0.55;

  void main() {
    gl_FragColor = vec4(1.0 - exp(-texture(from, vAt).rgb * STRENGTH), 1.0);
  }
`;

type Step = { target: WebGLRenderTarget; material: ShaderMaterial };

/** The soft light around lamps, lava, and all else that gives light. */
export class SoftGlow {
  /** Lies over the map, but under all that people put on it. */
  readonly object: Mesh<BufferGeometry, ShaderMaterial>;
  private readonly source = new WebGLRenderTarget(1, 1, {
    ...SMOOTH,
    depthBuffer: true,
    samples: 4,
  });
  private readonly halved: readonly WebGLRenderTarget[];
  private readonly steps: readonly Step[];
  private readonly window: Mesh<BufferGeometry, ShaderMaterial>;

  constructor() {
    const targets = (count: number) =>
      Array.from({ length: count }, () => new WebGLRenderTarget(1, 1, SMOOTH));
    this.halved = targets(HALVINGS);
    const spread = targets(HALVINGS - 1);
    const all = [this.source, ...this.halved];
    const down = this.halved.map((target, i) => ({
      target,
      material: over(halveShader, { from: all[i]?.texture }),
    }));
    const up = spread.map((target, i) => {
      const from = i === 0 ? all.at(-1) : spread[i - 1];
      const finer = all[HALVINGS - 1 - i];
      const pictures = { from: from?.texture, finer: finer?.texture };
      return { target, material: over(spreadShader, pictures) };
    });
    this.steps = [...down, ...up];
    this.window = new Mesh(wholeTriangle(), down[0]?.material);
    this.window.frustumCulled = false;

    const shown = over(
      shownShader,
      { from: spread.at(-1)?.texture },
      {
        ...BESIDE_TURTLES,
        transparent: true, // so that it comes after every block
        // What's bright already gets hardly any brighter.
        blending: CustomBlending,
        blendSrc: OneMinusDstColorFactor,
        blendDst: OneFactor,
      },
    );
    this.object = new Mesh(wholeTriangle(), shown);
    this.object.renderOrder = ORDER.glow;
    this.object.frustumCulled = false;
    this.object.visible = false;
  }

  /** Draws it anew, or none if nothing that gives light is in view. */
  refresh(
    renderer: WebGLRenderer,
    blocks: Object3D,
    camera: Camera,
    isAny: boolean,
  ): void {
    this.object.visible = isAny;
    if (!isAny) return;
    const window = renderer.getDrawingBufferSize(new Vector2());
    const sizeBy = (target: WebGLRenderTarget, share: number) =>
      target.setSize(
        Math.max(Math.ceil(window.width * share), 1),
        Math.max(Math.ceil(window.height * share), 1),
      );
    sizeBy(this.source, SHARPNESS);
    this.steps.forEach(({ target }, i) => {
      const halvings = i < HALVINGS ? i + 1 : 2 * HALVINGS - 1 - i;
      sizeBy(target, SHARPNESS / 2 ** halvings);
    });

    const { mask } = camera.layers;
    camera.layers.set(GLOWS);
    renderer.setRenderTarget(this.source);
    renderer.render(blocks, camera);
    camera.layers.mask = mask;
    for (const { target, material } of this.steps) {
      this.window.material = material;
      renderer.setRenderTarget(target);
      renderer.render(this.window, camera);
    }
    renderer.setRenderTarget(null);
  }
}

const SMOOTH = {
  type: HalfFloatType,
  minFilter: LinearFilter,
  magFilter: LinearFilter,
  depthBuffer: false,
};

function over(
  fragmentShader: string,
  pictures: Record<string, Texture | undefined>,
  rest: ShaderMaterialParameters = {},
): ShaderMaterial {
  const uniforms = Object.fromEntries(
    Object.entries(pictures).map(([name, value]) => [name, { value }]),
  );
  return new ShaderMaterial({
    uniforms,
    vertexShader: wholeWindow,
    fragmentShader,
    depthTest: false,
    depthWrite: false,
    ...rest,
  });
}

/** One triangle that reaches past every side of the window. */
function wholeTriangle(): BufferGeometry {
  const corners = [-1, -1, 0, 3, -1, 0, -1, 3, 0];
  return new BufferGeometry().setAttribute(
    "position",
    new Float32BufferAttribute(corners, 3),
  );
}
