import type { When } from "../../src/block-rules.ts";
import {
  DIRECTIONS,
  type Direction,
  opposite,
  type Point,
  sideOf,
} from "../../src/shape.ts";
import { rulesOf } from "./blockstates.ts";
import type { Json, Pack } from "./pack.ts";

// Mods put their pipes together in code, by what is beside them. Their shapes
// are written out here, and only the pictures and a few models come from the pack.

/** What a face shows. Without a piece, it's the part of the picture at its place. */
type Face = { texture: string; uv?: readonly number[]; rotation?: number };

type Pipe = {
  /** Where its middle starts and ends each way, in pixels. */
  middle: readonly [from: number, to: number];
  /** On each side of the middle that has no arm. */
  core: Face;
  /** Where it runs straight past that side, up and down on the picture. */
  past?: Face;
  /** Only where it has no other arm. */
  isPastAlone?: true;
  /** On the sides of an arm that points up. */
  arm: Face;
  /** How thick the arms are, if not as thick as the middle. */
  armFrom?: number;
  /** Its walls also show from inside. */
  isGlass?: boolean;
};

const WHOLE = [0, 0, 16, 16];
/** How to turn what points up so that it points to a side instead. */
export const FROM_UP: Record<Direction, Json> = {
  up: {},
  down: { x: 180 },
  north: { x: 90 },
  east: { x: 90, y: 90 },
  south: { x: 90, y: 180 },
  west: { x: 90, y: 270 },
};
const AXES: readonly (readonly [Direction, Direction])[] = [
  ["up", "down"],
  ["north", "south"],
  ["west", "east"],
];

/**
 * Draws the pipes of each mod whose blocks hide what is in them. Then it's the
 * mod's usual kind, such as Applied Energistics 2's glass cable.
 */
export function drawPipes(pack: Pack): void {
  for (const [block, blockstate] of pack.blocks) {
    const [model = ""] = rulesOf(blockstate).models;
    const drawn = pipeOf(pack, block, model);
    if (drawn) pack.blocks.set(block, drawn);
  }
}

function pipeOf(pack: Pack, block: string, model: string): Json | undefined {
  const own = pack.models.get(model);
  if (block === "ae2:cable_bus") {
    const cable = "ae2:part/cable";
    return drawn(pack, model, {
      middle: [6, 10],
      core: { texture: `${cable}/core/glass/transparent` },
      arm: { texture: `${cable}/glass/transparent` },
    });
  }
  if (block === "integrateddynamics:cable") {
    const face = { texture: "integrateddynamics:block/cable" };
    const id = "integrateddynamics:block/cable";
    return drawn(pack, id, { middle: [6, 10], core: face, arm: face });
  }
  if (own?.loader === "enderio:conduit") {
    const texture = "enderio:block/conduit/energy";
    return drawn(pack, model, {
      middle: [6.5, 9.5],
      core: { texture, uv: [10, 10, 16, 16] },
      arm: { texture, uv: [0, 0, 4, 13] },
      armFrom: 7,
    });
  }
  if (own?.loader === "modern_industrialization:pipe") {
    const face = {
      texture: "modern_industrialization:block/pipes/electricity",
    };
    return drawn(pack, model, { middle: [7, 9], core: face, arm: face });
  }
  if (own?.loader === "moderndynamics:pipe") {
    const texture = `moderndynamics:pipe/${own.pipeType}`;
    return drawn(pack, model, {
      middle: [5, 11],
      core: { texture: `${texture}/base` },
      past: {
        texture: `${texture}/straight`,
        uv: [5, 5, 11, 11],
        rotation: 90,
      },
      isPastAlone: true,
      arm: { texture: `${texture}/base` },
      isGlass: own.transparent,
    });
  }
  if (own?.loader === "pneumaticcraft:pressure_tube") {
    const tier = own.prefix ? `${own.prefix}_` : "";
    const sideWith = (isJoined: boolean, name: string) =>
      DIRECTIONS.map((side) => ({
        when: joined([side], isJoined),
        apply: {
          model: `pneumaticcraft:block/${tier}pressure_tube_${name}`,
          ...FROM_UP[side],
        },
      }));
    return {
      multipart: [
        ...sideWith(false, "disconnected"),
        ...sideWith(true, "connected"),
      ],
    };
  }
  const [, size] =
    /^mekanism:block\/transmitter\/(small|large)\//.exec(model) ?? [];
  if (!size) return undefined;
  const isSmall = size === "small";
  return drawn(pack, model, {
    middle: isSmall ? [5, 11] : [4, 12],
    core: { texture: "#center_down", uv: WHOLE },
    ...(block !== "mekanism:diversion_transporter" && {
      past: { texture: "#side", uv: WHOLE },
    }),
    arm: {
      texture: "#side",
      uv: isSmall ? [0, 4 / 3, 16, 44 / 3] : [0, 4, 16, 12],
    },
  });
}

/**
 * The rules of a pipe, by the sides where it joins others. The model becomes the
 * middle alone, as an inventory shows it.
 */
function drawn(pack: Pack, model: string, pipe: Pipe): Json {
  const { middle, core, past, arm, isGlass = false } = pipe;
  const [from, to] = middle;
  const thick = pipe.armFrom ?? from;
  const inside: Box = { from: [from, from, from], to: [to, to, to] };
  const reach: Box = {
    from: [thick, to, thick],
    to: [16 - thick, 16, 16 - thick],
  };
  const keep = (name: string, elements: Json[]) => {
    const id = `${model}/${name}`;
    pack.models.set(id, { parent: model, elements });
    return id;
  };
  const wall = (box: Box, side: Direction, face: Face) =>
    isGlass
      ? [faceOf(box, side, face), innerFaceOf(box, side, face)]
      : [faceOf(box, side, face)];

  const sides = DIRECTIONS.flatMap((side) => {
    const show = (name: string, face: Face, when: When) => ({
      when: { ...joined([side], false), ...when },
      apply: { model: keep(`${name}/${side}`, wall(inside, side, face)) },
    });
    if (!past) return [show("core", core, {})];
    // The first of them is up and down on this side's picture.
    const around = AXES.filter((axis) => !axis.includes(side));
    const runs = around.map((run) => {
      const others = around.flat().filter((other) => !run.includes(other));
      const ends = pipe.isPastAlone ? [opposite(side)] : [];
      return {
        ...joined(run, true),
        ...joined([...others, ...ends], false),
      };
    });
    const [along = {}, across = {}] = runs;
    const turned = { ...past, rotation: ((past.rotation ?? 0) + 270) % 360 };
    return [
      show("past", past, along),
      show("across", turned, across),
      show("core", core, { AND: runs.map(unless) }),
    ];
  });
  const walls = DIRECTIONS.filter((side) => side !== "up" && side !== "down");
  const armModel = keep(
    "arm",
    walls.flatMap((side) => wall(reach, side, arm)),
  );
  const { loader, ...own } = pack.models.get(model) ?? {};
  pack.models.set(model, {
    ...own,
    elements: DIRECTIONS.flatMap((side) => wall(inside, side, core)),
  });
  return {
    multipart: [
      ...sides,
      ...DIRECTIONS.map((side) => ({
        when: joined([side], true),
        apply: { model: armModel, ...FROM_UP[side] },
      })),
    ],
  };
}

type Box = { from: Point; to: Point };

function faceOf({ from, to }: Box, side: Direction, face: Face): Json {
  return { from, to, faces: { [side]: face } };
}

/** The same wall from the other side, as a box beside this one has it. */
function innerFaceOf({ from, to }: Box, side: Direction, face: Face): Json {
  const { x, y, z } = sideOf(side);
  const move = (corner: Point): Point => [
    corner[0] + x * (to[0] - from[0]),
    corner[1] + y * (to[1] - from[1]),
    corner[2] + z * (to[2] - from[2]),
  ];
  return faceOf({ from: move(from), to: move(to) }, opposite(side), face);
}

/** That a pipe joins others on all of these sides, or on none of them. */
function joined(sides: readonly Direction[], isJoined: boolean): When {
  return Object.fromEntries(sides.map((side) => [`joined_${side}`, isJoined]));
}

/** That not all of these are so. */
function unless(when: When): When {
  return {
    OR: Object.entries(when).map(([property, value]) => ({
      [property]: !value,
    })),
  };
}
