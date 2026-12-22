import { Color } from "three";
import { SEA_LEVEL } from "../world.ts";

/** The haze over the sea, for every material that shows something far away. */
export const HAZE = {
  hazeColor: { value: new Color() },
  /** How much of it there is, from none underground to 1. */
  haziness: { value: 0 },
  /** Whether the eye is under water, whose fog is all around it instead. */
  isInWater: { value: false },
};

/**
 * GLSL for how much haze hides of what's this far from the eye, from 0 to 1. It
 * needs the uniforms of HAZE. The haze lies low over the sea, so it hides what's
 * far away at the eye's own height, and hardly anything that's seen from above.
 * An eye under water sees the game's fog instead, as thick on every side.
 */
export const HAZE_OVER = /* glsl */ `
  uniform float haziness;
  uniform bool isInWater;

  const float SEA = ${(SEA_LEVEL - 0.6).toFixed(1)};
  const float HAZE_HEIGHT = 24.0;
  const float HAZE_DISTANCE = 260.0;

  float hazeOver(vec3 fromEye) {
    if (isInWater) return smoothstep(0.0, 96.0, length(fromEye));
    float eye = cameraPosition.y - SEA;
    float end = eye + fromEye.y;
    float low = max(min(eye, end), 0.0);
    float high = max(max(eye, end), 0.0);
    float isFlat = step(abs(fromEye.y), 0.01);
    float overSea = mix((high - low) / max(abs(fromEye.y), 0.01), step(0.0, eye), isFlat);
    float rise = max(high - low, 0.01) / HAZE_HEIGHT;
    float thickness = exp(-low / HAZE_HEIGHT) * (1.0 - exp(-rise)) / rise;
    float through = length(fromEye) * overSea * thickness / HAZE_DISTANCE;
    return (1.0 - exp(-through * through)) * haziness;
  }

  /**
   * How much the open sea hides of what's under its surface, from 0 to 1. Far
   * away and nearly level with the eye that's all of it, or an island would seem
   * to hang over the sea on whatever lies below. From higher up, a mine shows.
   */
  float sunkIn(vec3 fromEye) {
    float eye = cameraPosition.y - SEA;
    if (isInWater || eye < 0.0 || eye + fromEye.y > 0.0) return 0.0;
    float away = length(fromEye);
    float isFar = smoothstep(60.0, 110.0, away);
    return isFar * (1.0 - smoothstep(0.1, 0.35, -fromEye.y / away));
  }
`;
