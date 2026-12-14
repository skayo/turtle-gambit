import type { Direction, Point, Quad } from "./shape.ts";

const SLANT = Math.SQRT1_2;
const [COS, SIN] = [Math.cos(Math.PI / 6), Math.sin(Math.PI / 6)];

const SHADE: Record<Direction, number> = {
  up: 1,
  down: 0.5,
  north: 0.6,
  south: 0.6,
  east: 0.8,
  west: 0.8,
};

type Corner = { x: number; y: number; near: number };

export type View = {
  /** How wide a block is, as a share of the picture. */
  size: number;
  /** Where a corner shows, with the middle of the block at 0, 0. */
  seen: (corner: Point) => Corner;
  /** What doesn't fit is moved to the middle of the picture before it shrinks. */
  movesToFit?: true;
};

/** From above the block's corner, with its north side on the right. */
export const IN_INVENTORY: View = {
  size: 0.625,
  movesToFit: true,
  seen: ([x, y, z]) => {
    const [east, up, south] = [x - 0.5, y - 0.5, z - 0.5];
    const near = (east - south) * SLANT;
    return {
      x: -(east + south) * SLANT,
      y: near * SIN - up * COS,
      near: up * SIN + near * COS,
    };
  },
};

/** Straight from above, with north at the top. */
export const FROM_ABOVE: View = {
  size: 1,
  seen: ([x, y, z]) => ({ x: x - 0.5, y: z - 0.5, near: y }),
};

/** Draws a block as it looks in a view, or smaller if it wouldn't fit. */
export function drawSmallBlock(
  pen: CanvasRenderingContext2D,
  quads: readonly Quad[],
  sheet: ImageBitmap,
  view: View,
): void {
  const placed = quads
    .map((quad) => ({ quad, corners: quad.corners.map(view.seen) }))
    .filter(({ corners }) => facesViewer(corners))
    .sort((a, b) => nearness(a.corners) - nearness(b.corners));
  const all = placed.flatMap(({ corners }) => corners);
  const { middle, size } = fitOf(all, view);
  const scale = pen.canvas.width * size;

  pen.save();
  pen.translate(pen.canvas.width / 2, pen.canvas.height / 2);
  for (const { quad, corners } of placed) {
    const onIcon = withoutSeams(
      corners.map(({ x, y, near }) => ({
        x: (x - middle.x) * scale,
        y: (y - middle.y) * scale,
        near,
      })),
    );
    pen.save();
    pen.beginPath();
    for (const { x, y } of onIcon) pen.lineTo(x, y);
    pen.clip();
    lay(pen, quad, onIcon);
    pen.drawImage(pictureOf(quad, sheet), 0, 0, 1, 1);
    pen.restore();
  }
  pen.restore();
}

/** What goes in the middle of a picture, and how wide a block is on it. */
export function fitOf(
  corners: readonly Corner[],
  { size, movesToFit }: View,
): { middle: { x: number; y: number }; size: number } {
  const largestAround = (middle: { x: number; y: number }) => {
    const ends = corners.flatMap(({ x, y }) => [x - middle.x, y - middle.y]);
    return 0.5 / Math.max(...ends.map(Math.abs));
  };
  const own = { x: 0, y: 0 };
  if (!movesToFit || largestAround(own) >= size) {
    return { middle: own, size: Math.min(size, largestAround(own)) };
  }
  const halfway = (ends: number[]) =>
    (Math.min(...ends) + Math.max(...ends)) / 2;
  const middle = {
    x: halfway(corners.map(({ x }) => x)),
    y: halfway(corners.map(({ y }) => y)),
  };
  return { middle, size: Math.min(size, largestAround(middle)) };
}

// Faces that only meet leave a faint line where each covers half a pixel, so
// every face reaches a little past its edges.
function withoutSeams(corners: readonly Corner[]): Corner[] {
  const middle = (end: "x" | "y") =>
    corners.reduce((sum, corner) => sum + corner[end], 0) / corners.length;
  const [x, y] = [middle("x"), middle("y")];
  return corners.map((corner) => {
    const reach = 0.6 / (Math.hypot(corner.x - x, corner.y - y) || 1);
    return {
      x: corner.x + (corner.x - x) * reach,
      y: corner.y + (corner.y - y) * reach,
      near: corner.near,
    };
  });
}

function facesViewer([a, b, , d]: readonly Corner[]): boolean {
  if (!a || !b || !d) return false;
  return (b.x - a.x) * (d.y - a.y) - (b.y - a.y) * (d.x - a.x) < -1e-6;
}

function nearness(corners: readonly Corner[]): number {
  return corners.reduce((sum, { near }) => sum + near, 0);
}

/** Stretches the pen so that a picture 1 wide lands on the face's corners. */
function lay(
  pen: CanvasRenderingContext2D,
  { uv }: Quad,
  [a, b, , d]: readonly Corner[],
): void {
  const [from, down, , right] = uv;
  if (!a || !b || !d || !from || !down || !right) return;
  const [u1, v1] = [down[0] - from[0], down[1] - from[1]];
  const [u2, v2] = [right[0] - from[0], right[1] - from[1]];
  const scale = 1 / (u1 * v2 - u2 * v1);
  const perU = {
    x: ((b.x - a.x) * v2 - (d.x - a.x) * v1) * scale,
    y: ((b.y - a.y) * v2 - (d.y - a.y) * v1) * scale,
  };
  const perV = {
    x: ((d.x - a.x) * u1 - (b.x - a.x) * u2) * scale,
    y: ((d.y - a.y) * u1 - (b.y - a.y) * u2) * scale,
  };
  pen.transform(
    perU.x,
    perU.y,
    perV.x,
    perV.y,
    a.x - from[0] * perU.x - from[1] * perV.x,
    a.y - from[0] * perU.y - from[1] * perV.y,
  );
}

/** A face's whole picture, colored in and shaded. */
function pictureOf(
  { tile, color, direction, isEvenlyLit }: Quad,
  sheet: ImageBitmap,
): OffscreenCanvas {
  const [column, row, width] = tile;
  const size = width * 16;
  const picture = new OffscreenCanvas(size, size);
  const pen = picture.getContext("2d");
  if (!pen) return picture;
  const from = [column * 16, row * 16, size, size, 0, 0, size, size] as const;
  const light = isEvenlyLit ? 1 : SHADE[direction];
  pen.drawImage(sheet, ...from);
  pen.globalCompositeOperation = "multiply";
  pen.fillStyle = `rgb(${color.map((c) => c * light * 255).join(" ")})`;
  pen.fillRect(0, 0, size, size);
  pen.globalCompositeOperation = "destination-in";
  pen.drawImage(sheet, ...from);
  return picture;
}
