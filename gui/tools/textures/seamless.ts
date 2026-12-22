import { AROUND, type Joins, WAYS } from "../../src/seamless.ts";

/** A picture of a model that changes where its block joins up with others. */
export type Seamless = {
  /** What it shows beside nothing that it joins. */
  alone: string;
  /** What it shows else, in the order of the page's `Seamless`. */
  pictures: string[];
  joins: Joins;
};

/**
 * Where each mod keeps the pictures of a face in one file, row by row. Each is
 * named by the sides it joins up on, which are top, right, bottom, and left, and
 * by the corners, which go from 1 at the top right to 4 at the top left.
 */
const LAYOUTS = {
  full: [
    "- R RL L RB BL TRB RBL",
    "B RB2 RBL23 BL3 TR TL TRL TBL",
    "TB TRB12 TRBL1234 TBL34 TRB1 RBL2 TRB2 RBL3",
    "T TR1 TRL14 TL4 TRL4 TBL3 TRL1 TBL4",
    "TRBL13 TRBL TRBL12 TRBL23 TRBL2 TRBL3 TRBL134 TRBL124",
    "TRBL24 x TRBL14 TRBL34 TRBL1 TRBL4 TRBL234 TRBL123",
  ],
  simple: ["- TRBL B L", "RL TB R T", "TRB RBL RB BL", "TRL TBL TR TL"],
  horizontal: ["- R RL L"],
  vertical: ["-", "B", "TB", "T"],
  optifine: [
    "- R RL L RB BL TRB RBL TRBL1 TRBL2 TRBL34 TRBL14",
    "B RB2 RBL23 BL3 TR TL TRL TBL TRBL4 TRBL3 TRBL23 TRBL12",
    "TB TRB12 TRBL1234 TBL34 TRB2 RBL3 TRB1 RBL2 TRBL134 TRBL124 TRBL13 TRBL24",
    "T TR1 TRL14 TL4 TRL1 TBL4 TRL4 TBL3 TRBL234 TRBL123 TRBL",
  ],
  createAllAround: [
    "- T B TB x x x x",
    "L TL BL TBL TL4 BL3 x x",
    "R TR RB TRB TR1 RB2 x x",
    "RL TRL RBL TRBL TRBL1 TRBL4 TRBL14 x",
    "TBL3 TBL4 TBL34 TRBL3 TRBL13 TRBL34 TRBL134 x",
    "TRB2 TRB1 TRB12 TRBL2 TRBL12 TRBL24 TRBL124 x",
    "TRL4 TRL1 TRL14 TRBL23 TRBL123 TRBL234 TRBL1234 x",
    "RBL3 RBL2 RBL23 x x x x x",
  ],
  createSideways: ["- RL", "R L"],
  createUpright: ["- T", "B TB"],
  createRectangle: [
    "B RB RBL BL",
    "TB TRB TRBL TBL",
    "T TR TRL TL",
    "- R RL L",
  ],
} as const;
export type Layout = keyof typeof LAYOUTS;

const LETTERS = [..."TRBL1234"];
const CELL = /^(.+)#(\d+),(\d+)\/(\d+)$/;

/** One of the square pictures in a file that holds some number of them across. */
function cellOf(texture: string, x: number, y: number, across: number) {
  return `${texture}#${x},${y}/${across}`;
}

/** The file that a picture is in, and which piece of it, if it isn't all of it. */
export function fileOf(picture: string): {
  texture: string;
  piece?: { x: number; y: number; across: number };
} {
  const [, texture, ...numbers] = CELL.exec(picture) ?? [];
  const [x = 0, y = 0, across = 1] = numbers.map(Number);
  return texture ? { texture, piece: { x, y, across } } : { texture: picture };
}

/** How many pictures a file that is laid out one way holds across. */
export function acrossIn(layout: string): number {
  if (layout === "pieced") return 5;
  return isLayout(layout) ? LAYOUTS[layout][0].split(" ").length : 1;
}

export function isLayout(name: string): name is Layout {
  return name in LAYOUTS;
}

/** The five pictures that quarters show, which some files keep in one row. */
export function picturesInRow(texture: string): string[] {
  return [0, 1, 2, 3, 4].map((x) => cellOf(texture, x, 0, 5));
}

/** The pictures of a face, in the page's order, out of a file laid out one way. */
export function picturesIn(texture: string, layout: Layout): string[] {
  const rows = LAYOUTS[layout].map((row) => row.split(" "));
  const across = rows[0]?.length ?? 1;
  const cells = new Map(
    rows.flatMap((row, y) =>
      row
        .map((name, x) => [name, cellOf(texture, x, y, across)] as const)
        .filter(([name]) => name !== "x")
        .map(([name, cell]) => [bitsOf([...name], LETTERS), cell] as const),
    ),
  );
  const known = [...cells.keys()].reduce((all, way) => all | way, 0);
  const ways = known < 16 ? [...Array(16).keys()] : WAYS;
  return ways.map((way) => cells.get(way & known) ?? texture);
}

/** The five pictures that quarters show, where a second file holds four of them. */
export function picturesBeside(alone: string, joined: string): string[] {
  const [all, upOrDown, toSide, noCorner] = [0, 1, 2, 3].map((i) =>
    cellOf(joined, i % 2, Math.floor(i / 2), 2),
  ) as [string, string, string, string];
  return [alone, all, upOrDown, toSide, noCorner];
}

/** The pictures of a pillar's sides, which join up with what's above and below. */
export function picturesOfPillar(
  alone: string,
  [top, middle, bottom]: readonly [string, string, string],
): string[] {
  return [...Array(16).keys()].map((way) => {
    const [isUnder, isOver] = [way & 1, way & 4];
    return isUnder && isOver ? middle : isUnder ? bottom : isOver ? top : alone;
  });
}

/** The places around a face with these names, with a bit for each. */
export function bitsOf(
  names: readonly string[],
  all: readonly string[],
): number {
  return AROUND.reduce(
    (bits, _, i) => (names.includes(all[i] ?? "") ? bits | (1 << i) : bits),
    0,
  );
}
