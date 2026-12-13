import { LinearMipmapLinearFilter, NearestFilter, Texture } from "three";

/**
 * GLSL that reads a tile off the block sheet, in `uniform sampler2D sheet`.
 * `at` goes from 0, 0 at the picture's top left to 1, 1. The sheet holds its
 * colors multiplied by how opaque they are, and this divides them again.
 */
export const PICTURE = /* glsl */ `
  uniform sampler2D sheet;

  vec4 picture(vec3 tile, vec2 at) {
    float pixels = tile.z * 16.0;
    vec2 moved = max(abs(dFdx(at)), abs(dFdy(at))) * pixels;
    float level = clamp(log2(max(moved.x, moved.y)), 0.0, 4.0);
    // Stays half a pixel inside the tile, so its neighbors never bleed in.
    float margin = 0.5 * exp2(ceil(level)) / pixels;
    vec2 inside = clamp(at, margin, 1.0 - margin);
    vec2 tilesOnSheet = vec2(textureSize(sheet, 0)) / 16.0;
    vec4 read = textureLod(sheet, (tile.xy + inside * tile.z) / tilesOnSheet, level);
    return vec4(read.rgb / max(read.a, 0.001), read.a);
  }
`;

export function sheetTexture(levels: readonly ImageBitmap[]): Texture {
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
