import { BoxGeometry, EdgesGeometry } from "three";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import type { Position } from "../world.ts";

// Just outside the block, so the lines don't sink into its faces.
const SIZE = 1.004;

/** A thin frame around the block under the pointer. */
export class BlockOutline {
  readonly object: LineSegments2;

  constructor() {
    const edges = new EdgesGeometry(new BoxGeometry(SIZE, SIZE, SIZE));
    this.object = new LineSegments2(
      new LineSegmentsGeometry().fromEdgesGeometry(edges),
      new LineMaterial({
        color: "#ffffff",
        linewidth: 2,
        transparent: true,
        opacity: 0.8,
      }),
    );
    this.object.visible = false;
  }

  around(position: Position | undefined): void {
    this.object.visible = position !== undefined;
    if (position) this.object.position.set(position.x, position.y, position.z);
  }
}
