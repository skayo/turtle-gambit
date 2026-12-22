import { Color, type Vector3 } from "three";
import type { BlockShapes } from "../block-shapes.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import { type Position, plus, SEA_LEVEL, UP } from "../world.ts";

/** How high water stands in its block where there's none above it. */
export const SURFACE = 8 / 9;
/** The same for the sea, as a height on the map. */
export const SEA_SURFACE = SEA_LEVEL - 1.5 + SURFACE;

/** What shows in the sea where it goes on past what anybody has seen. */
export const UNSEEN_WATER = [0.05, 0.14, 0.34] as const;

/**
 * The game's fog under water in an ocean, once the eyes are used to it, but less
 * purely blue, so that kelp and stone keep their colors longer.
 */
export const WATER_FOG = new Color(0.07, 0.15, 0.55);

type Liquids = Pick<BlockShapes, "liquidIn">;

export function isWater(sight: Sight, shapes: Liquids): boolean {
  return sight ? shapes.liquidIn(sight)?.name === "minecraft:water" : false;
}

/**
 * Whether water is part of the sea, and not a cave's. Turtles may have seen the
 * floor of the sea and not all the water over it, so what's unseen counts as water.
 */
export function isInSea(
  { x, y, z }: Position,
  seen: Pick<SeenWorld, "blockAt">,
  shapes: Liquids,
): boolean {
  for (let height = y; height < SEA_LEVEL; height++) {
    const sight = seen.blockAt({ x, y: height, z });
    if (sight !== undefined && !isWater(sight, shapes)) return false;
  }
  return y < SEA_LEVEL;
}

/** Whether an eye is under the surface of water that a turtle has seen. */
export function isUnderWater(
  { x, y, z }: Vector3,
  seen: Pick<SeenWorld, "blockAt">,
  shapes: Liquids,
): boolean {
  const cell = { x: Math.round(x), y: Math.round(y), z: Math.round(z) };
  if (!isWater(seen.blockAt(cell), shapes)) return false;
  const isDeeper = isWater(seen.blockAt(plus(cell, UP)), shapes);
  return isDeeper || y - cell.y + 0.5 < SURFACE;
}

/**
 * GLSL for a color under so many blocks of water, which takes the red out of
 * daylight first and adds a blue of its own. By a lamp there's less of both, and
 * it comes to an end, so that rock and ore on a deep floor can still be told apart.
 * `waterOver` reads the light of a corner, so that pixels have less to do. Of the
 * water over that, the eye only looks through what's below itself, and through
 * none if it's in the water too, where there's fog instead, as in the game.
 */
export const UNDER_WATER = /* glsl */ `
  const vec3 DEEP_WATER = vec3(0.04, 0.12, 0.3);
  const vec3 LOST_A_BLOCK = vec3(0.07, 0.03, 0.018);
  const float BLUE_A_BLOCK = 0.05;
  const float MOST_BLOCKS = 5.0;

  vec4 waterOver(vec3 light, float eyeOver) {
    float between = clamp(eyeOver, 0.0, light.z);
    float deep = MOST_BLOCKS * (1.0 - exp(-between / MOST_BLOCKS));
    float dim = deep * (1.0 - light.x);
    return vec4(exp(-dim * LOST_A_BLOCK), 1.0 - exp(-dim * BLUE_A_BLOCK));
  }

  vec3 underWater(vec3 color, vec4 water) {
    return color * water.rgb + DEEP_WATER * water.a;
  }
`;
