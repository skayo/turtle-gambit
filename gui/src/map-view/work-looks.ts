import { Color, ShaderMaterial, Vector3 } from "three";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import type { Region } from "../region.ts";
import type { Preview } from "../work-left.ts";
import { vertexShader } from "./block-faces.ts";
import { ORDER } from "./draw-order.ts";
import { edgesOf } from "./edges.ts";
import type { Pass } from "./sections.ts";
import { PICTURE, type SheetPictures } from "./sheet-picture.ts";
import { BESIDE_TURTLES } from "./turtle-mark.ts";

export const TO_DIG = "#ffb429";
export const TO_PLACE = "#7fd4ff";

const OVER_BLOCKS = {
  transparent: true, // so that it comes after every solid block
  // In front of the block that fills the same space.
  polygonOffset: true,
  polygonOffsetFactor: -2,
  polygonOffsetUnits: -2,
  ...BESIDE_TURTLES,
};

const tintVertexShader = /* glsl */ `
  attribute vec3 color;
  varying vec3 vColor;
  varying vec2 vAt;

  void main() {
    vColor = color;
    vAt = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const tintShader = /* glsl */ `
  uniform vec3 low;
  uniform vec3 high;
  varying vec3 vColor;
  varying vec2 vAt;

  const vec3 TINT = ${inShader(TO_DIG)};
  const float BLOCKS_TO_FADE = 6.0;

  // How far the view is out of the region, as a share of the way to fade.
  float outside() {
    vec3 off = max(max(low - cameraPosition, cameraPosition - high), 0.0);
    return smoothstep(0.0, BLOCKS_TO_FADE, length(off));
  }

  void main() {
    vec2 pixel = fwidth(vAt);
    vec2 edge = 1.0 - smoothstep(pixel * 0.6, pixel * 1.6, min(vAt, 1.0 - vAt));
    // From far away, the edges would fill the whole block.
    float isNear = 1.0 - smoothstep(0.08, 0.35, max(pixel.x, pixel.y));
    float line = max(edge.x, edge.y) * isNear;
    float shown = ON_WALLS ? 1.0 : outside();
    gl_FragColor = vec4(TINT * mix(vColor, vec3(1.0), line * 0.5), (0.2 + line * 0.24) * shown);
  }
`;

const plannedShader = /* glsl */ `
  flat varying vec4 vTile;
  varying vec3 vColor;
  centroid varying vec2 vAt;

  const vec3 BLUE = ${inShader(TO_PLACE)};

  ${PICTURE}

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (shown.a < 0.5) discard;
    vec3 lit = shown.rgb * vColor;
    vec3 blue = BLUE * (0.35 + dot(lit, vec3(0.5)));
    gl_FragColor = vec4(mix(lit, blue, 0.55), 0.6);
  }
`;

/**
 * Amber, with a line around each block, over what's left to dig in a region.
 * From outside, all sides of that show its shape. From inside they would only be
 * in the way, so there it's just on the walls of what's open already.
 */
export function asToDig({ low, high }: Region): Pass {
  const uniforms = {
    low: { value: new Vector3(low.x, low.y, low.z) },
    high: { value: new Vector3(high.x, high.y, high.z) },
  };
  const tint = (isOnWalls: boolean) =>
    new ShaderMaterial({
      uniforms,
      defines: { ON_WALLS: `${isOnWalls}` }, // three.js leaves out a plain false
      vertexShader: tintVertexShader,
      fragmentShader: tintShader,
      depthWrite: false,
      ...OVER_BLOCKS,
    });
  return { materials: [tint(true), tint(false)], order: ORDER.toDig };
}

/** See through and blue, for the blocks that aren't there yet. */
export function asPlanned({ uniforms }: SheetPictures): Pass[] {
  const look = {
    uniforms,
    vertexShader,
    fragmentShader: plannedShader,
    ...OVER_BLOCKS,
  };
  const nearest = new ShaderMaterial({ ...look, colorWrite: false });
  const shown = new ShaderMaterial({ ...look, depthWrite: false });
  return [
    { materials: [nearest, nearest], order: ORDER.nearestPlanned },
    { materials: [shown, shown], order: ORDER.planned },
  ];
}

const LINES: Record<Preview["stage"], { linewidth: number; opacity: number }> =
  {
    "under way": { linewidth: 2, opacity: 1 },
    later: { linewidth: 1.5, opacity: 0.55 },
    "not started": { linewidth: 2, opacity: 1 },
  };

/** A line along the edges of some regions, dashed for what hasn't started. */
export function outlineOf(
  regions: readonly Region[],
  color: string,
  stage: Preview["stage"],
): LineSegments2 {
  const geometry = new LineSegmentsGeometry().setPositions(edgesOf(regions));
  const material = new LineMaterial({
    color,
    ...LINES[stage],
    transparent: true,
    depthWrite: false,
    dashed: stage === "not started",
    dashSize: 0.6, // in blocks
    gapSize: 0.4,
  });
  const lines = new LineSegments2(geometry, material);
  lines.computeLineDistances();
  lines.renderOrder = ORDER.outlines;
  return lines;
}

/** A color as the page shows it, which a shader writes without changing it. */
function inShader(color: string): string {
  const { r, g, b } = new Color(color).convertLinearToSRGB();
  return `vec3(${[r, g, b].map((share) => share.toFixed(3)).join(", ")})`;
}
