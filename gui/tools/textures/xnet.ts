import type { When } from "../../src/block-rules.ts";
import { DIRECTIONS, type Direction } from "../../src/shape.ts";
import type { Json, Pack } from "./pack.ts";
import { FROM_UP } from "./pipes.ts";

// XNet's cables say in their state what is on each side of them, which is
// another cable, a block, or nothing. Only the mod's code draws them.

const COLORS = ["blue", "red", "yellow", "green", "routing"];
const MIDDLE = [6.4, 9.6] as const;
const PLATE = [3.2, 12.8] as const;
const THICKNESS = 1.6;
const JOINED = "cable|block";
/** What is above, right of, below, and left of each side's picture. */
const AROUND: Record<Direction, readonly Direction[]> = {
  up: ["north", "east", "south", "west"],
  down: ["south", "east", "north", "west"],
  north: ["up", "west", "down", "east"],
  east: ["up", "north", "down", "south"],
  south: ["up", "east", "down", "west"],
  west: ["up", "south", "down", "north"],
};
/** The picture for each way a line can run, and where it runs on it. */
const LINES: readonly (readonly [name: string, ends: readonly number[]])[] = [
  ["none_", []],
  ["end_", [3]],
  ["", [1, 3]],
  ["corner_", [0, 3]],
  ["three_", [0, 2, 3]],
  ["cross_", [0, 1, 2, 3]],
];

/** Draws XNet's cables and connectors by their state. */
export function drawXnet(pack: Pack): void {
  for (const [block, { variants }] of pack.blocks) {
    const model = variants?.[""]?.model;
    if (pack.models.get(model)?.loader !== "xnet:cableloader") continue;
    const isAdvanced = block === "xnet:advanced_connector";
    const parts = COLORS.flatMap((color, i) =>
      partsIn(pack, `xnet:block/cable${i}`, isAdvanced).map(
        ({ when, apply }) => ({ when: { color, ...when }, apply }),
      ),
    );
    pack.blocks.set(block, { multipart: parts });
  }
}

type Part = { when: When; apply: Json };

/** The parts of a cable in one color, whose pictures lie in one folder. */
function partsIn(pack: Pack, folder: string, isAdvanced: boolean): Part[] {
  const keep = (name: string, elements: Json[]) => {
    const id = `${folder}/${name}`;
    pack.models.set(id, { elements });
    return id;
  };
  const middle = DIRECTIONS.flatMap((side) =>
    [...Array(16).keys()].map((way) => {
      const ends = [0, 1, 2, 3].filter((end) => way & (1 << end));
      const { name, rotation } = lineTo(ends);
      const texture = `${folder}/normal_${name}netcable`;
      const model = keep(`${side}/${way}`, [
        boxOf(MIDDLE, MIDDLE, { [side]: { texture, rotation } }),
      ]);
      const around = AROUND[side].map((next, end) => [
        next,
        ends.includes(end) ? JOINED : "none",
      ]);
      return {
        when: { [side]: "none", ...Object.fromEntries(around) },
        apply: { model },
      };
    }),
  );

  const line = { texture: `${folder}/normal_netcable`, rotation: 90 };
  const edge = { texture: "xnet:block/connector_side" };
  const kind = isAdvanced ? "advanced_connector" : "connector";
  const plate = 16 - THICKNESS;
  const arm = keep("arm", [boxOf(MIDDLE, [MIDDLE[1], 16], onSides(line))]);
  const connector = keep(kind, [
    boxOf(MIDDLE, [MIDDLE[1], plate], onSides(line)),
    boxOf(PLATE, [plate, 16], {
      ...onSides(edge),
      up: edge,
      down: { texture: `${folder}/${kind}` },
    }),
  ]);
  const arms = DIRECTIONS.flatMap((side) => [
    { when: { [side]: "cable" }, apply: { model: arm, ...FROM_UP[side] } },
    {
      when: { [side]: "block" },
      apply: { model: connector, ...FROM_UP[side] },
    },
  ]);
  return [...middle, ...arms];
}

/** The picture of a line that runs to these ends of it, and how it's turned. */
function lineTo(ends: readonly number[]): { name: string; rotation: number } {
  for (const [name, own] of LINES) {
    for (const quarters of [0, 1, 2, 3]) {
      const turned = own.map((end) => (end + quarters) % 4);
      const isSame = turned.every((end) => ends.includes(end));
      if (isSame && turned.length === ends.length) {
        return { name, rotation: quarters * 90 };
      }
    }
  }
  return { name: "none_", rotation: 0 };
}

type Ends = readonly [from: number, to: number];

/** A box as wide each way as `across`, each of whose faces shows a whole picture. */
function boxOf(across: Ends, up: Ends, faces: Record<string, Json>): Json {
  return {
    from: [across[0], up[0], across[0]],
    to: [across[1], up[1], across[1]],
    faces: Object.fromEntries(
      Object.entries(faces).map(([side, face]) => [
        side,
        { uv: [0, 0, 16, 16], ...face },
      ]),
    ),
  };
}

function onSides(face: Json): Record<string, Json> {
  return { north: face, east: face, south: face, west: face };
}
