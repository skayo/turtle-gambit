import { Matrix4, Vector3 } from "three";
import { boxQuads, DIRECTIONS, type Direction, type Quad } from "../shape.ts";
import { type Position, SIDES } from "../world.ts";

type Picture = Pick<ImageData, "data" | "width" | "height">;

// The mod stands a carried item on its edge against the turtle's side, with the
// top of its picture toward the front.
const BESIDE_TURTLE = { left: beside(-0.4065), right: beside(0.4065) };

/** An item's flat picture as the game draws it in 3D, at the turtle's side. */
export function carriedItem(picture: Picture, side: "left" | "right"): Quad[] {
  const place = BESIDE_TURTLE[side];
  return thickened(picture).map((quad) => ({
    ...quad,
    direction: turned(quad.direction, place),
    corners: quad.corners.map((corner) =>
      new Vector3(...corner).applyMatrix4(place).toArray(),
    ),
  }));
}

/** Every pixel as a small cube, without the sides where two pixels touch. */
function thickened({ data, width, height }: Picture): Quad[] {
  const pixelAt = (column: number, row: number): number[] | undefined => {
    const at = (row * width + column) * 4;
    const isInside = column >= 0 && column < width && row >= 0 && row < height;
    const isSeen = isInside && (data[at + 3] ?? 0) > 0;
    return isSeen ? [...data.subarray(at, at + 3)] : undefined;
  };
  const quads: Quad[] = [];
  for (let row = 0; row < height; row++) {
    for (let column = 0; column < width; column++) {
      const pixel = pixelAt(column, row);
      if (!pixel) continue;
      const bottom = height - 1 - row;
      const cube = boxQuads(
        [column / width, bottom / height, 7.5 / 16],
        [(column + 1) / width, (bottom + 1) / height, 8.5 / 16],
      );
      const touching: Partial<Record<Direction, number[]>> = {
        up: pixelAt(column, row - 1),
        down: pixelAt(column, row + 1),
        west: pixelAt(column - 1, row),
        east: pixelAt(column + 1, row),
      };
      const [red = 0, green = 0, blue = 0] = pixel;
      const color = [red / 255, green / 255, blue / 255] as const;
      for (const quad of cube) {
        if (!touching[quad.direction]) quads.push({ ...quad, color });
      }
    }
  }
  return quads;
}

function turned(direction: Direction, place: Matrix4): Direction {
  const { x, y, z } = SIDES[DIRECTIONS.indexOf(direction)] as Position;
  const to = new Vector3(x, y, z).transformDirection(place).round();
  const i = SIDES.findIndex(
    (s) => s.x === to.x && s.y === to.y && s.z === to.z,
  );
  return DIRECTIONS[i] ?? direction;
}

function beside(offset: number): Matrix4 {
  // biome-ignore format: a matrix reads best as rows
  return new Matrix4().set(
    0, 0, -1, 1 + offset,
    1, 0, 0, 0,
    0, -1, 0, 1,
    0, 0, 0, 1,
  );
}
