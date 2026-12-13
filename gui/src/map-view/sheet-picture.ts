import {
  DataTexture,
  FloatType,
  LinearMipmapLinearFilter,
  NearestFilter,
  RGBAFormat,
  Texture,
} from "three";
import type { Animation } from "../pack-index.ts";
import type { Tile } from "../shape.ts";

const TICK_MS = 50;
const STILL = -1;

/**
 * GLSL that reads a tile off the block sheet, in the frame it shows now. It needs
 * the uniforms of SheetPictures, and a tile from `tileAsVec4`. `at` goes from
 * 0, 0 at the picture's top left to 1, 1. The sheet holds its colors multiplied
 * by how opaque they are, and this divides them again.
 */
export const PICTURE = /* glsl */ `
  uniform sampler2D sheet;
  uniform sampler2D frames;

  vec4 picture(vec4 tile, vec2 at) {
    float pixels = tile.z * 16.0;
    vec2 moved = max(abs(dFdx(at)), abs(dFdy(at))) * pixels;
    float level = clamp(log2(max(moved.x, moved.y)), 0.0, 4.0);
    // Stays half a pixel inside the tile, so its neighbors never bleed in.
    float margin = 0.5 * exp2(ceil(level)) / pixels;
    vec2 inside = clamp(at, margin, 1.0 - margin) * tile.z;
    vec2 tilesOnSheet = vec2(textureSize(sheet, 0)) / 16.0;

    bool moves = tile.w >= 0.0;
    vec4 now = moves ? texelFetch(frames, ivec2(tile.w, 0), 0) : vec4(tile.xy, 0.0, 0.0);
    vec4 read = textureLod(sheet, (now.xy + inside) / tilesOnSheet, level);
    if (now.z > 0.0) {
      vec4 next = texelFetch(frames, ivec2(tile.w, 1), 0);
      read = mix(read, textureLod(sheet, (next.xy + inside) / tilesOnSheet, level), now.z);
    }
    return vec4(read.rgb / max(read.a, 0.001), read.a);
  }
`;

export function tileAsVec4([column, row, width, , animation]: Tile): number[] {
  return [column, row, width, animation ?? STILL];
}

/**
 * The block sheet, and which frame each moving picture on it shows. As in the
 * game, they all started at once and keep the same time.
 */
export class SheetPictures {
  readonly uniforms: {
    sheet: { value: Texture };
    /** A column for each animation, with its frame and the one after. */
    frames: { value: DataTexture };
  };
  private readonly animations: readonly Animation[];
  private readonly numbers: Float32Array;
  private tick = -1;

  constructor(sheet: readonly ImageBitmap[], animations: readonly Animation[]) {
    this.animations = animations;
    const columns = Math.max(animations.length, 1);
    this.numbers = new Float32Array(columns * 2 * 4);
    this.uniforms = {
      sheet: { value: sheetTexture(sheet) },
      frames: {
        value: new DataTexture(this.numbers, columns, 2, RGBAFormat, FloatType),
      },
    };
  }

  /** Shows the frames of a moment, in milliseconds. */
  showAt(now: number): void {
    const tick = Math.floor(now / TICK_MS);
    if (tick === this.tick) return;
    this.tick = tick;
    const nextRow = this.numbers.length / 2;
    this.animations.forEach((animation, i) => {
      const { frame, next, share } = showing(animation, tick);
      this.numbers.set([frame[0], frame[1], share], i * 4);
      this.numbers.set([next[0], next[1]], nextRow + i * 4);
    });
    this.uniforms.frames.value.needsUpdate = true;
  }

  /** How many milliseconds until one of these animations looks different. */
  untilChange(animations: Iterable<number>, now: number): number {
    const tick = Math.floor(now / TICK_MS);
    const changes = [...animations].flatMap((i) => {
      const animation = this.animations[i];
      return animation ? [showing(animation, tick).ticksLeft] : [];
    });
    return (tick + Math.min(...changes)) * TICK_MS - now;
  }
}

/** The frame that shows at a tick, and how much of the next shows through it. */
function showing({ frames, fades }: Animation, tick: number) {
  const length = frames.reduce((sum, [, , ticks]) => sum + ticks, 0);
  let left = tick % length;
  const i = frames.findIndex(([, , ticks]) => {
    if (left < ticks) return true;
    left -= ticks;
    return false;
  });
  const frame = frames[i] ?? [0, 0, 1];
  return {
    frame,
    next: frames[(i + 1) % frames.length] ?? frame,
    share: fades ? left / frame[2] : 0,
    ticksLeft: fades ? 1 : frame[2] - left,
  };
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
