import { Vector3 } from "three";
import type { Faces } from "./faces.ts";

const CORNERS = 6; // of a face's two triangles
const ONCE_EACH = [0, 1, 2, 5]; // which of those to take for each corner once
// An order stays good until the eye has moved this far, or by this much of its
// distance, whichever is more.
const BLOCKS_TO_MOVE = 1;
const SHARE_TO_MOVE = 0.05;

/**
 * The see through faces of a mesh. One shows through another only if it's drawn
 * before it, so as in the game they're sorted by how far away they are.
 */
export class ClearFaces {
  /** Where they start in the mesh's index, after the solid ones. */
  readonly start: number;
  private readonly triangles: readonly number[];
  private readonly middles: readonly Vector3[];
  private sortedFor: Vector3 | undefined;

  constructor({ position, triangles }: Pick<Faces, "position" | "triangles">) {
    this.start = triangles.solid.length;
    this.triangles = triangles.clear;
    const count = triangles.clear.length / CORNERS;
    this.middles = Array.from({ length: count }, (_, face) => {
      const middle = new Vector3();
      for (const i of ONCE_EACH) {
        const corner = triangles.clear[face * CORNERS + i] ?? 0;
        const point = position.slice(corner * 3, corner * 3 + 3);
        middle.add(new Vector3(...point));
      }
      return middle.divideScalar(ONCE_EACH.length);
    });
  }

  /**
   * The corners of every triangle, from back to front for an eye in the mesh's
   * own space. There are none if the last order is still good.
   */
  sortedFrom(eye: Vector3): number[] | undefined {
    const [nearBy] = this.middles;
    if (!nearBy) return undefined;
    const toMove = Math.max(
      BLOCKS_TO_MOVE,
      eye.distanceTo(nearBy) * SHARE_TO_MOVE,
    );
    if (this.sortedFor && this.sortedFor.distanceTo(eye) < toMove) {
      return undefined;
    }
    this.sortedFor = eye.clone();

    const away = this.middles.map((middle) => middle.distanceToSquared(eye));
    const backToFront = away
      .map((_, face) => face)
      .sort((a, b) => (away[b] ?? 0) - (away[a] ?? 0));
    return backToFront.flatMap((face) =>
      this.triangles.slice(face * CORNERS, (face + 1) * CORNERS),
    );
  }
}
