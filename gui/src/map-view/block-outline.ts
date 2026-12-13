import { BoxGeometry, EdgesGeometry } from "three";
import { LineMaterial } from "three/examples/jsm/lines/LineMaterial.js";
import { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/examples/jsm/lines/LineSegmentsGeometry.js";
import type { Quad } from "../shape.ts";
import type { Position } from "../world.ts";
import { ORDER } from "./draw-order.ts";

// Keeps the lines just outside the block, so they don't sink into its faces.
const ROOM = 0.004;

/** A thin frame around the block under the pointer. */
export class BlockOutline {
  readonly object: LineSegments2;

  constructor() {
    const edges = new EdgesGeometry(new BoxGeometry());
    this.object = new LineSegments2(
      new LineSegmentsGeometry().fromEdgesGeometry(edges),
      new LineMaterial({
        color: "#ffffff",
        linewidth: 2,
        transparent: true,
        opacity: 0.8,
      }),
    );
    this.object.renderOrder = ORDER.outlines;
    this.object.visible = false;
  }

  hide(): void {
    this.object.visible = false;
  }

  around({ x, y, z }: Position, quads: readonly Quad[]): void {
    const [across, up, deep] = ([0, 1, 2] as const).map((axis) => {
      const ends = quads.flatMap(({ corners }) => corners.map((c) => c[axis]));
      const [low, high] = [Math.min(...ends), Math.max(...ends)];
      return { middle: (low + high) / 2 - 0.5, size: high - low + ROOM };
    });
    if (!across || !up || !deep) return;
    this.object.visible = true;
    this.object.position.set(x + across.middle, y + up.middle, z + deep.middle);
    this.object.scale.set(across.size, up.size, deep.size);
  }
}
