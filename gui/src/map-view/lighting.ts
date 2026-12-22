import { Color } from "three";
import { SEA_LEVEL } from "../world.ts";
import { SEA_SURFACE } from "./water.ts";

// Daylight falls into an open shaft and from there into a mine, down to any depth.
const LOWEST_OUTDOORS = SEA_LEVEL - 4;

/** How the map is lit. Every material that draws blocks shares these. */
export const LIGHTING = {
  /** The light where there's none, so that ores and turtles still show there. */
  darkness: { value: new Color(0.96, 0.96, 0.98) },
  daylight: { value: new Color(1, 1, 1) },
  /** What a lamp adds where daylight doesn't get to. */
  lamplight: { value: new Color(0.8, 0.5, 0.18) },
};

/**
 * Whether a place is under the sky or in the sea, and not in a mine, by the light
 * that `Faces` has for a corner there. Only outdoors is there any sun or shade.
 */
export function isOutdoors(sky: number, water: number, height: number) {
  return sky > 0 && (water > 0 || height > LOWEST_OUTDOORS);
}

/**
 * GLSL that shows a color in the light of a place at some height. It needs the
 * uniforms of LIGHTING, and the light that `Faces` has for each corner.
 */
export const LIT = /* glsl */ `
  uniform vec3 darkness;
  uniform vec3 daylight;
  uniform vec3 lamplight;

  // The game makes the upper levels of light count for more than the lower ones.
  float brightness(float level) {
    return level / (4.0 - 3.0 * level);
  }

  // The colors of the game's light map by day. Lamps are orange from afar, and
  // white up close.
  vec3 lightOf(vec3 light) {
    float lamp = brightness(light.x) * 1.5;
    vec3 lamps = lamp * vec3(1.0, (lamp * 0.6 + 0.4) * 0.6 + 0.4, lamp * lamp * 0.6 + 0.4);
    vec3 sum = clamp(lamps + daylight * brightness(light.y), 0.0, 1.0);
    vec3 dim = 1.0 - sum;
    return mix(sum, 1.0 - dim * dim * dim * dim, 0.5);
  }

  // As isOutdoors has it, from 0 to 1, so that there's no line between the two.
  float outdoors(vec3 light, float height) {
    float isHigh = smoothstep(${LOWEST_OUTDOORS.toFixed(1)}, ${(SEA_LEVEL - 1).toFixed(1)}, height);
    return max(min(light.z, 1.0), isHigh);
  }

  vec3 lit(vec3 color, vec3 light, float height) {
    vec3 shown = mix(darkness, vec3(1.0), lightOf(light));
    float isDark = 1.0 - brightness(light.y) * outdoors(light, height);
    return color * (shown + lamplight * brightness(light.x) * isDark);
  }
`;

/**
 * GLSL that shows a color as `lit` does in a mine. Outdoors a face is warm in the
 * sun and cool in the shade. It needs LIT, SUN_AT, and RIPPLES.
 */
export const SUNLIT = /* glsl */ `
  const float SEA_SURFACE = ${SEA_SURFACE.toFixed(4)};
  const vec3 SUNSHINE = vec3(0.76, 0.6, 0.38);
  const vec3 SHADE = vec3(0.68, 0.71, 0.77);
  // The water over the sea floor hides enough of it, and a turtle has to stand
  // out from the sand there.
  const vec3 SHADE_IN_SEA = vec3(1.12);

  // How bright the game draws a face by its side, which its color holds already.
  float shadeOf(vec3 facing) {
    if (facing == vec3(0.0)) return 1.0;
    vec3 share = facing * facing;
    return dot(share, vec3(0.6, (3.0 + facing.y) / 4.0, 0.8));
  }

  // The sun stands so low that flat ground would get little of it. The sea and
  // its floor do, so that the water stays as deep a blue.
  float sunOn(vec3 facing, float height) {
    if (facing == vec3(0.0)) return 0.8;
    float faces = max(dot(facing, TOWARD_SUN), 0.0);
    float more = height > SEA_SURFACE + 0.05 ? 1.0 : 0.15;
    return (pow(faces, 0.6) + more * max(facing.y, 0.0)) / shadeOf(facing);
  }

  // Keeps sand and cherry leaves from turning all white in the sun. By channel
  // alone they would lose their color, and by the brightest one turn orange.
  vec3 softened(vec3 color) {
    const float BRIGHT = 0.7;
    vec3 over = max(color - BRIGHT, 0.0) / (1.0 - BRIGHT);
    vec3 paler = min(color, BRIGHT) + (1.0 - BRIGHT) * (1.0 - exp(-over));
    float most = max(color.r, max(color.g, color.b));
    float shown = max(paler.r, max(paler.g, paler.b));
    return mix(paler, color * shown / max(most, 0.001), 0.5);
  }

  // The light outdoors, by how much of the sun gets to a face.
  vec3 lightOutdoors(vec3 light, float sun, vec3 facing, float height) {
    vec3 lamps = lamplight * brightness(light.x) * mix(0.8, 0.2, sun);
    vec3 shade = mix(SHADE, SHADE_IN_SEA, min(light.z, 1.0));
    return shade + SUNSHINE * sun * sunOn(facing, height) + lamps;
  }

  vec3 sunlit(vec3 color, vec3 light, vec3 place, vec3 facing) {
    vec3 inside = lit(color, light, place.y);
    float share = smoothstep(0.0, 1.0, light.y) * outdoors(light, place.y);
    if (share <= 0.0) return inside;
    bool isLit = facing == vec3(0.0) || dot(facing, TOWARD_SUN) > 0.0;
    float sun = isLit ? sunAt(place, facing) : 0.0;
    vec3 outside = softened(color * lightOutdoors(light, sun, facing, place.y));
    vec3 shown = mix(inside, outside, share);
    if (light.z > 0.0) shown *= 1.0 + sun * dancingUnder(place, light.z);
    return shown;
  }
`;
