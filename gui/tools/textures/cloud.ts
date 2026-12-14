import { blank, type Picture } from "./tile.ts";

const SIZE = 32;
// Each fits a whole number of times across and down, so that the edges meet.
const WAVES = [
  { across: 1, down: 2, start: 0 },
  { across: 3, down: -1, start: 1.3 },
  { across: -2, down: 3, start: 4.1 },
  { across: 4, down: 2, start: 2.2 },
];
const [DARKEST, LIGHTEST] = [130, 255];

/**
 * Soft patches of gray, which XyCraft draws in code for what glows in its ores
 * and then colors in. In the game they also drift.
 */
export function cloud(): Picture {
  const picture = blank(SIZE);
  for (let y = 0; y < SIZE; y++) {
    for (let x = 0; x < SIZE; x++) {
      const heights = WAVES.map(({ across, down, start }) =>
        Math.sin(((across * x + down * y) / SIZE) * 2 * Math.PI + start),
      );
      const height = heights.reduce((sum, one) => sum + one) / WAVES.length;
      const gray = DARKEST + ((height + 1) / 2) * (LIGHTEST - DARKEST);
      picture.data.set([gray, gray, gray, 255], (y * SIZE + x) * 4);
    }
  }
  return picture;
}
