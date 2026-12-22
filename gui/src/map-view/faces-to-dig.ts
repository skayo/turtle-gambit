import { overlapOf, placesIn, type Region } from "../region.ts";
import { plainBox, quadsOf, sideOf, WHITE, WHOLE_BLOCK } from "../shape.ts";
import type { WorkLeft } from "../work-left.ts";
import { type Position, plus } from "../world.ts";
import { type Faces, SHADE } from "./faces.ts";
import { SECTION } from "./sections.ts";

const SIDES = quadsOf([plainBox(...WHOLE_BLOCK)], [WHITE]);
// What's beside a block in the section can be in the next one.
const ACROSS = SECTION + 2;
const NO_TILE = [0, 0, 0, 0];

/**
 * The outside of all that's left to dig in a section. Where two such places
 * touch, there's nothing to see between them. A side that lies on the wall of an
 * open place counts as solid, and one in the middle of the rock as clear.
 */
export function facesToDig(
  work: Pick<WorkLeft, "isToDig" | "isOpen"> & {
    preview: { digs: readonly Region[] };
  },
  origin: Position,
): Faces {
  const isLeft = new Uint8Array(ACROSS ** 3);
  const indexOf = ({ x, y, z }: Position) =>
    x -
    origin.x +
    1 +
    ACROSS * (y - origin.y + 1 + ACROSS * (z - origin.z + 1));
  for (const region of work.preview.digs) {
    for (const place of placesIn(overlapOf(region, around(origin, 1)))) {
      if (work.isToDig(place)) isLeft[indexOf(place)] = 1;
    }
  }

  const faces: Faces = {
    position: [],
    uv: [],
    tile: [],
    color: [],
    light: [], // it's a sign, and as bright anywhere
    facing: [],
    glow: [],
    triangles: { solid: [], clear: [], seaEnd: [] },
    moving: new Set(),
  };
  for (const place of placesIn(around(origin, 0))) {
    const index = indexOf(place);
    if (!isLeft[index]) continue;
    for (const { direction, corners, uv } of SIDES) {
      const { x, y, z } = sideOf(direction);
      if (isLeft[index + x + ACROSS * (y + ACROSS * z)]) continue;
      const first = faces.position.length / 3;
      corners.forEach(([a, b, c], i) => {
        faces.position.push(
          place.x - origin.x + a - 0.5,
          place.y - origin.y + b - 0.5,
          place.z - origin.z + c - 0.5,
        );
        faces.uv.push(...(uv[i] ?? []));
        faces.tile.push(...NO_TILE);
        faces.color.push(...Array<number>(3).fill(SHADE[direction]));
      });
      const isOnWall = work.isOpen(plus(place, { x, y, z }));
      const triangles = [0, 1, 2, 0, 2, 3].map((corner) => first + corner);
      faces.triangles[isOnWall ? "solid" : "clear"].push(...triangles);
    }
  }
  return faces;
}

/** A section, with some room on every side. */
function around({ x, y, z }: Position, room: number): Region {
  const last = SECTION - 1 + room;
  return {
    low: { x: x - room, y: y - room, z: z - room },
    high: { x: x + last, y: y + last, z: z + last },
  };
}
