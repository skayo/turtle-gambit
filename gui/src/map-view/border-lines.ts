import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";

/** Behind blocks, the borders show only this much. */
const SHOWING_THROUGH = 0.25;

/** Both ends of each line, as three numbers for each end. */
export type Ends = number[];

/** The same lines twice, where one pair shows faintly through blocks. */
export function linesIn(
  color: string,
  order: number,
  linewidth = 2,
): LineSegments2[] {
  return [SHOWING_THROUGH, 1].map((opacity) => {
    const material = new LineMaterial({
      color,
      linewidth,
      opacity,
      transparent: true,
      depthWrite: false,
      depthTest: opacity === 1,
    });
    const lines = new LineSegments2(new LineSegmentsGeometry(), material);
    lines.renderOrder = order;
    lines.frustumCulled = false; // their place changes all the time
    return lines;
  });
}

export function draw(lines: readonly LineSegments2[], ends: Ends): void {
  for (const line of lines) {
    line.geometry.dispose();
    line.geometry = new LineSegmentsGeometry().setPositions(ends);
  }
}
