/** A tile's column, row, and width in the block sheet, counted in 16 pixels. */
export type Tile = readonly [column: number, row: number, width: number];

/** The first tile on every sheet. A block without a picture colors it in. */
export const WHITE: Tile = [0, 0, 1];
