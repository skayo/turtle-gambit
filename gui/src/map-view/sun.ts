import { Vector3 } from "three";
import type { PackIndex } from "../pack-index.ts";
import { tileAsVec4 } from "./sheet-picture.ts";

/**
 * Which way the sun stands, for all that it lights: in the west southwest in the
 * afternoon, so that the usual view from the southeast sees one side lit and the
 * other in the shade. In the game it goes straight from east to west. Any lower,
 * and the game would start its sunset.
 */
export const TOWARD_SUN = new Vector3(-0.75, 0.41, 0.52).normalize();

const NO_TILE = [0, 0, 0, 0];

export function sunUniforms(sky: PackIndex["sky"]) {
  return {
    towardSun: { value: TOWARD_SUN },
    sunTile: { value: sky ? tileAsVec4(sky.sun) : NO_TILE },
  };
}

/**
 * GLSL for what the sun adds to the sky in some direction. It needs PICTURE and
 * the uniforms from `sunUniforms`.
 */
export const SUN = /* glsl */ `
  uniform vec3 towardSun;
  uniform vec4 sunTile;

  // Half as wide as the game's picture of it, seen from one block away.
  const float SUN_REACH = 0.3;

  vec3 sunIn(vec3 toward) {
    vec3 right = normalize(cross(towardSun, vec3(0.0, 1.0, 0.0)));
    vec3 up = cross(right, towardSun);
    float ahead = max(dot(toward, towardSun), 0.001);
    vec2 off = vec2(dot(toward, right), -dot(toward, up)) / ahead / SUN_REACH;
    vec3 shown = picture(sunTile, off * 0.5 + 0.5).rgb;
    bool isSun = sunTile.z > 0.0 && max(abs(off.x), abs(off.y)) < 1.0;
    return isSun ? shown : vec3(0.0);
  }
`;
