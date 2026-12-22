import type { Box, Size } from "./map-view/viewpoint.ts";

/** As far as the list of turtles is from the sides of the window. */
const FROM_EDGE_PX = 8;
const AROUND_TURTLE_PX = 8;
/** Up to this width, the screen has more room above or below than beside it. */
const NARROW_PX = 760;

const COLUMNS = ["right", "left", "beside list", "center"] as const;
type Column = (typeof COLUMNS)[number];
type Row = "top" | "middle" | "bottom";

/** Where a turtle's screen is in the window, and in which of its sizes. */
export type Place<S extends Size> = {
  size: S;
  column: Column;
  row: Row;
  box: Box;
};

export type Room = {
  window: Size;
  /** The list of turtles, which people click through while a screen is open. */
  list: Box;
  /** What the turtle that the screen is about fills of the window. */
  turtle: readonly Box[];
};

/**
 * Finds a place for a turtle's screen that leaves the turtle in sight, in the
 * first of its sizes that has one, and off the list if there's any. A screen
 * that's open stays on its side as long as it can, and never shrinks there.
 */
export function placeFor<S extends Size>(
  sizes: readonly [S, ...S[]],
  room: Room,
  current?: Place<S>,
): Place<S> {
  const { window, list, turtle } = room;
  const kept = turtle.map((box) => grown(box, AROUND_TURTLE_PX));
  const all = sizes.flatMap((size) => placesOf(size, room));
  const free = all.filter(
    ({ box }) => fits(box, window) && !kept.some((part) => overlap(part, box)),
  );
  const staying = free.filter(
    ({ column, row, size }) =>
      column === current?.column &&
      row === current.row &&
      size.width >= current.size.width,
  );
  const wanted = [...staying, ...free];
  const offList = wanted.find(({ box }) => !overlap(list, box));
  const coveredBy = ({ box }: Place<S>) =>
    kept.reduce((sum, part) => sum + shared(part, box), 0);
  return (
    offList ??
    wanted[0] ??
    all.reduce((a, b) => (coveredBy(b) < coveredBy(a) ? b : a))
  );
}

/** Every place for one size, the best ones first. */
function placesOf<S extends Size>(size: S, { window, list }: Room): Place<S>[] {
  const isNarrow = window.width <= NARROW_PX;
  const rows: Row[] = isNarrow
    ? ["bottom", "top", "middle"]
    : ["middle", "bottom", "top"];
  const [spareX, spareY] = [
    window.width - size.width,
    window.height - size.height,
  ];
  const lefts: Record<Column, number> = {
    right: spareX - FROM_EDGE_PX,
    left: FROM_EDGE_PX,
    "beside list": list.right + FROM_EDGE_PX,
    center: spareX / 2,
  };
  const tops: Record<Row, number> = {
    top: FROM_EDGE_PX,
    middle: spareY / 2,
    bottom: spareY - FROM_EDGE_PX,
  };
  return COLUMNS.flatMap((column) =>
    rows.map((row) => {
      const left = keptIn(lefts[column], spareX);
      const top = keptIn(tops[row], spareY);
      const [right, bottom] = [left + size.width, top + size.height];
      return { size, column, row, box: { left, top, right, bottom } };
    }),
  );
}

/** Within the window, or as far out on both sides if it doesn't fit. */
function keptIn(start: number, spare: number): number {
  const isTooLarge = spare < 0;
  const kept = isTooLarge ? spare / 2 : Math.min(Math.max(start, 0), spare);
  return Math.round(kept);
}

/** To the pixel, since a size in the game's own pixels can end within one. */
function fits({ left, top, right, bottom }: Box, { width, height }: Size) {
  return left >= -1 && top >= -1 && right <= width + 1 && bottom <= height + 1;
}

function grown({ left, top, right, bottom }: Box, by: number): Box {
  return {
    left: left - by,
    top: top - by,
    right: right + by,
    bottom: bottom + by,
  };
}

export function overlap(a: Box, b: Box): boolean {
  return shared(a, b) > 0;
}

/** How many square pixels two boxes share. */
function shared(a: Box, b: Box): number {
  const width = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const height = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return Math.max(width, 0) * Math.max(height, 0);
}
