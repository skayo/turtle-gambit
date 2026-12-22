import { Color } from "three";

/** How the map is lit. Every material that draws blocks shares these. */
export const LIGHTING = {
  /** The light where there's none, so that a tunnel without lamps shows its ores. */
  darkness: { value: new Color(0.8, 0.8, 0.84) },
  daylight: { value: new Color(1, 1, 1) },
  /** What a lamp adds, also in daylight, which the game's own lamps don't. */
  lamplight: { value: new Color(0.8, 0.5, 0.18) },
};

/**
 * GLSL that shows a color in the light of a place. It needs the uniforms of
 * LIGHTING, and the light that `Faces` has for each corner.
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

  vec3 lit(vec3 color, vec3 light) {
    vec3 shown = mix(darkness, vec3(1.0), lightOf(light));
    return color * (shown + lamplight * brightness(light.x));
  }
`;
