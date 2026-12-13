import { Matrix4, Vector3 } from "three";
import {
  DIRECTIONS,
  type Direction,
  type Point,
  plainBox,
  type Quad,
  quadsOf,
  sideOf,
  WHITE,
} from "./shape.ts";

type Picture = Pick<ImageData, "data" | "width" | "height">;

// The mod stands a carried item on its edge against the turtle's side, with the
// top of its picture toward the front.
const BESIDE_TURTLE = { left: beside(-0.4065), right: beside(0.4065) };

/** An item's flat picture as the game draws it in 3D, at the turtle's side. */
export function carriedItem(
  picture: Picture,
  side: "left" | "right",
): readonly Quad[] {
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
  const pixelAt = (column: number, row: number): Point | undefined => {
    const at = (row * width + column) * 4;
    const isInside = column >= 0 && column < width && row >= 0 && row < height;
    const [red = 0, green = 0, blue = 0, opacity = 0] = data.subarray(
      at,
      at + 4,
    );
    if (!isInside || opacity === 0) return undefined;
    return [red / 255, green / 255, blue / 255];
  };
  const quads: Quad[] = [];
  const size = 16 / width;
  for (let row = 0; row < height; row++) {
    for (let column = 0; column < width; column++) {
      const color = pixelAt(column, row);
      if (!color) continue;
      const [x, y] = [column * size, (height - 1 - row) * size];
      const cube = plainBox([x, y, 7.5], [x + size, y + size, 8.5]);
      const touching: Partial<Record<Direction, Point>> = {
        up: pixelAt(column, row - 1),
        down: pixelAt(column, row + 1),
        west: pixelAt(column - 1, row),
        east: pixelAt(column + 1, row),
      };
      for (const quad of quadsOf([cube], [WHITE])) {
        if (!touching[quad.direction]) quads.push({ ...quad, color });
      }
    }
  }
  return quads;
}

function turned(direction: Direction, place: Matrix4): Direction {
  const { x, y, z } = sideOf(direction);
  const to = new Vector3(x, y, z).transformDirection(place).round();
  const now = DIRECTIONS.find((d) => {
    const side = sideOf(d);
    return side.x === to.x && side.y === to.y && side.z === to.z;
  });
  return now ?? direction;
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
