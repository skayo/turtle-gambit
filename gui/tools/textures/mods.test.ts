import assert from "node:assert/strict";
import { test } from "node:test";
import { choicesFor } from "../../src/block-rules.ts";
import {
  DIRECTIONS,
  type Direction,
  type Quad,
  quadsOf,
} from "../../src/shape.ts";
import type { Block } from "../../src/world.ts";
import { rulesOf } from "./blockstates.ts";
import { invisibleIn } from "./invisible.ts";
import { hasArms } from "./joining.ts";
import { drawMachines } from "./machines.ts";
import { modelOf } from "./models.ts";
import type { Pack } from "./pack.ts";
import { packOf } from "./pack-of.ts";
import { drawPipes } from "./pipes.ts";
import type { Seamless } from "./seamless.ts";
import { drawXnet } from "./xnet.ts";

type Shown = {
  side: Direction;
  /** What it shows by itself, if it joins up. */
  picture?: string;
  quad: Quad;
};

/** What the page adds to the state of a pipe that joins nothing. */
const APART = Object.fromEntries(
  DIRECTIONS.map((side) => [`joined_${side}`, false]),
);

/** The faces of a block, each with the name of its picture. */
function shownBy(
  pack: Pack,
  block: string,
  state: Block["state"] = {},
): Shown[] {
  const { rules, models } = rulesOf(pack.blocks.get(block));
  return choicesFor(rules, { ...APART, ...state }).flatMap(([choice]) => {
    const { boxes, patches, textures } = modelOf(
      pack,
      models[choice?.model ?? -1] ?? "",
    );
    const pictures = textures.map((_, i) => [i, 0, 1, 0] as const);
    return quadsOf([...boxes, ...(patches ?? [])], pictures, choice).map(
      (quad) => ({
        side: quad.direction,
        picture: nameOf(textures[quad.tile[0]]),
        quad,
      }),
    );
  });
}

function nameOf(texture?: string | Seamless): string | undefined {
  return typeof texture === "string" ? texture : texture?.alone;
}

function countOf(shown: readonly Shown[], picture: string): number {
  return shown.filter((face) => face.picture === picture).length;
}

/** A pack that has every picture its models name. */
function packWith(files: Record<string, unknown>): Pack {
  const pack = packOf(files, []);
  pack.hasTexture = () => true;
  return pack;
}

const box = (texture: string, more = {}) => ({
  elements: [
    {
      from: [0, 0, 0],
      to: [16, 16, 16],
      faces: { north: { texture, ...more }, up: { texture, ...more } },
    },
  ],
});
const only = (model: string) => ({ variants: { "": { model } } });

test("a pipe has an arm where it joins, and its middle shows elsewhere", () => {
  const pack = packWith({
    "assets/ae2/blockstates/cable_bus": only("ae2:block/cable_bus"),
    "assets/ae2/models/block/cable_bus": { loader: "ae2:cable_bus" },
  });
  drawPipes(pack);
  const middle = "ae2:part/cable/core/glass/transparent";
  const arm = "ae2:part/cable/glass/transparent";
  const alone = shownBy(pack, "ae2:cable_bus");
  const joined = shownBy(pack, "ae2:cable_bus", { joined_east: true });
  const armFaces = joined.filter(({ picture }) => picture === arm);
  const reach = armFaces.flatMap(({ quad }) => quad.corners.map(([x]) => x));

  assert.equal(hasArms(pack.blocks.get("ae2:cable_bus")), true);
  assert.equal(countOf(alone, middle), 6);
  assert.equal(alone.length, 6);
  assert.equal(countOf(joined, middle), 5);
  assert.equal(countOf(joined, arm), 4);
  assert.deepEqual([Math.min(...reach), Math.max(...reach)], [10 / 16, 1]);
});

const PIPE = "moderndynamics:item_pipe";
function packOfPipe(transparent: boolean): Pack {
  const folder = "assets/moderndynamics";
  const pack = packWith({
    [`${folder}/blockstates/item_pipe`]: only("moderndynamics:block/pipe"),
    [`${folder}/models/block/pipe`]: {
      loader: "moderndynamics:pipe",
      pipeType: "item",
      transparent,
    },
  });
  drawPipes(pack);
  return pack;
}

test("a pipe goes straight on between two others, unless it has a third arm", () => {
  const pack = packOfPipe(false);
  const straight = (...sides: Direction[]) =>
    countOf(
      shownBy(
        pack,
        PIPE,
        Object.fromEntries(sides.map((side) => [`joined_${side}`, true])),
      ),
      "moderndynamics:pipe/item/straight",
    );

  assert.equal(straight("up", "down"), 4);
  assert.equal(straight("east", "west"), 4);
  assert.equal(straight("up", "east"), 0);
  assert.equal(straight("north", "south", "up"), 0);
});

test("a pipe of glass shows its walls from inside too", () => {
  assert.equal(shownBy(packOfPipe(false), PIPE).length, 6);
  assert.equal(shownBy(packOfPipe(true), PIPE).length, 12);
});

test("a wide Mekanism pipe is thicker than a small one, in its own pictures", () => {
  const folder = "assets/mekanism";
  const pipe = (size: string, name: string) => ({
    [`${folder}/blockstates/${name}`]: only(
      `mekanism:block/transmitter/${size}/${name}`,
    ),
    [`${folder}/models/block/transmitter/${size}/${name}`]: {
      loader: "mekanism:transmitter",
      textures: { side: `mod:${name}/side`, center_down: `mod:${name}/end` },
    },
  });
  const pack = packWith({
    ...pipe("small", "basic_universal_cable"),
    ...pipe("large", "basic_mechanical_pipe"),
    ...pipe("large", "diversion_transporter"),
  });
  drawPipes(pack);
  const widthOf = (block: string) =>
    Math.max(
      ...shownBy(pack, block).flatMap(({ quad }) =>
        quad.corners.map(([x]) => x * 16),
      ),
    );
  const run = { joined_up: true, joined_down: true };

  assert.equal(widthOf("mekanism:basic_universal_cable"), 11);
  assert.equal(widthOf("mekanism:basic_mechanical_pipe"), 12);
  const cable = shownBy(pack, "mekanism:basic_universal_cable", run);
  assert.equal(countOf(cable, "mod:basic_universal_cable/end"), 0);
  // This one keeps its open ends in sight.
  const diversion = shownBy(pack, "mekanism:diversion_transporter", run);
  assert.equal(countOf(diversion, "mod:diversion_transporter/end"), 4);
});

test("a pressure tube is put together out of its mod's models", () => {
  const folder = "assets/pneumaticcraft";
  const part = (name: string) => ({
    [`${folder}/models/block/advanced_pressure_tube_${name}`]: {
      elements: [
        {
          from: [4, 12, 4],
          to: [12, 16, 12],
          faces: { up: { texture: `mod:${name}` } },
        },
      ],
    },
  });
  const pack = packWith({
    [`${folder}/blockstates/advanced_pressure_tube`]: only("mod:block/tube"),
    "assets/mod/models/block/tube": {
      loader: "pneumaticcraft:pressure_tube",
      prefix: "advanced",
    },
    ...part("connected"),
    ...part("disconnected"),
  });
  drawPipes(pack);
  const shown = shownBy(pack, "pneumaticcraft:advanced_pressure_tube", {
    joined_west: true,
  });

  assert.equal(countOf(shown, "mod:disconnected"), 5);
  assert.deepEqual(
    shown.filter((face) => face.picture === "mod:connected").map((f) => f.side),
    ["west"],
  );
});

test("an XNet cable's line runs to the sides that its state names", () => {
  const pack = packWith({
    "assets/xnet/blockstates/netcable": only("xnet:block/netcable"),
    "assets/xnet/blockstates/connector": only("xnet:block/netcable"),
    "assets/xnet/models/block/netcable": { loader: "xnet:cableloader" },
  });
  drawXnet(pack);
  const none = {
    north: "none",
    east: "none",
    south: "none",
    west: "none",
    up: "none",
    down: "none",
  };
  const onTop = (state: object) => {
    const block = "xnet:netcable";
    const top = shownBy(pack, block, { color: "red", ...none, ...state })
      .filter(({ side, quad }) => side === "up" && !quad.hiddenFrom)
      .find(({ picture }) => picture?.includes("normal"));
    return top?.picture?.replace("xnet:block/", "");
  };

  assert.equal(onTop({}), "cable1/normal_none_netcable");
  assert.equal(onTop({ color: "green" }), "cable3/normal_none_netcable");
  assert.equal(onTop({ north: "cable" }), "cable1/normal_end_netcable");
  assert.equal(
    onTop({ north: "cable", south: "cable" }),
    "cable1/normal_netcable",
  );
  assert.equal(
    onTop({ north: "cable", east: "block" }),
    "cable1/normal_corner_netcable",
  );
  const connector = shownBy(pack, "xnet:connector", {
    color: "blue",
    ...none,
    west: "block",
  });
  assert.equal(countOf(connector, "xnet:block/cable0/connector"), 1);
  assert.equal(
    connector.find((face) => face.picture === "xnet:block/cable0/connector")
      ?.quad.direction,
    "east",
  );
});

test("a machine of Modern Industrialization is its casing with pictures over it", () => {
  const folder = "assets/modern_industrialization";
  const pack = packWith({
    [`${folder}/blockstates/mixer`]: only(
      "modern_industrialization:block/mixer",
    ),
    [`${folder}/models/block/mixer`]: {
      loader: "modern_industrialization:machine",
      casing: "lv",
      default_overlays: {
        top: "mod:top",
        top_s: "mod:top_off",
        side: "mod:side",
        front: "mod:front",
      },
    },
    [`${folder}/models/machine_casing/lv`]: box("mod:casing"),
  });
  drawMachines(pack);
  const shown = shownBy(pack, "modern_industrialization:mixer");

  assert.deepEqual(
    shown.map(({ side, picture }) => `${side} ${picture}`).sort(),
    [
      "east mod:side",
      "north mod:casing",
      "north mod:front",
      "south mod:side",
      "up mod:casing",
      "up mod:top_off",
      "west mod:side",
    ],
  );
});

test("a disk drive turns with its state, also when it faces up", () => {
  const folder = "assets/refinedstorage";
  const pack = packWith({
    [`${folder}/blockstates/disk_drive`]: only(
      "refinedstorage:block/disk_drive",
    ),
    [`${folder}/models/block/disk_drive`]: {
      loader: "refinedstorage:disk_drive",
    },
    [`${folder}/models/block/disk_drive/base`]: {
      elements: [
        {
          from: [0, 0, 0],
          to: [16, 16, 16],
          faces: { north: { texture: "mod:front" } },
        },
      ],
    },
  });
  drawMachines(pack);
  const frontOf = (direction: string) =>
    shownBy(pack, "refinedstorage:disk_drive", { direction })[0]?.side;

  assert.deepEqual(
    ["north", "east", "west", "up_south", "down_east"].map(frontOf),
    ["north", "east", "west", "up", "down"],
  );
});

test("a backpack has the parts and the colors of its state", () => {
  const folder = "assets/sophisticatedbackpacks";
  const id = "sophisticatedbackpacks:block/gold_backpack";
  const parts =
    "base straps left_pouch left_tank right_pouch right_tank front_pouch battery".split(
      " ",
    );
  const pack = packWith({
    [`${folder}/blockstates/gold_backpack`]: {
      variants: { "facing=north": { model: id } },
    },
    [`${folder}/models/block/gold_backpack`]: {
      parent: "sophisticatedbackpacks:block/backpack",
      textures: { clips: "mod:gold" },
    },
    [`${folder}/models/block/backpack`]: {
      loader: "sophisticatedbackpacks:backpack",
      textures: { clips: "mod:leather" },
    },
    ...Object.fromEntries(
      parts.map((part) => [
        `${folder}/models/block/backpack_${part}`,
        box(part === "base" ? "#clips" : `mod:${part}`, { tintindex: 0 }),
      ]),
    ),
  });
  drawMachines(pack);
  const shown = shownBy(pack, "sophisticatedbackpacks:gold_backpack", {
    facing: "south",
    left_tank: true,
    right_tank: false,
    battery: false,
  });
  const pictures = new Set(shown.map(({ picture }) => picture));

  assert.deepEqual([...pictures].sort(), [
    "mod:front_pouch",
    "mod:gold",
    "mod:left_tank",
    "mod:right_pouch",
    "mod:straps",
  ]);
  assert.ok(shown.some(({ side }) => side === "south"));
  assert.deepEqual(
    shown[0]?.quad.color.map((part) => Math.round(part * 255)),
    [0xcc, 0x61, 0x3a],
  );
});

test("a block that only names its pictures or another block shows them", () => {
  const pack = packWith({
    "assets/immersiveengineering/blockstates/capacitor": only("mod:block/c"),
    "assets/immersiveengineering/blockstates/conveyor_vertical":
      only("mod:block/belt"),
    "assets/enderio/blockstates/painted_stairs": only("mod:block/painted"),
    "assets/mod/blockstates/stairs": {
      variants: { "facing=west": { model: "mod:block/stairs", y: 270 } },
    },
    "assets/mod/blockstates/cube": only("mod:block/energy"),
    "assets/mod/models/block/c": {
      loader: "immersiveengineering:conf_sides",
      type: "side_top_bottom",
      base_name: "mod:c",
    },
    "assets/mod/models/block/belt": {
      loader: "immersiveengineering:models/conveyor",
      conveyorType: "immersiveengineering:vertical",
    },
    "assets/immersiveengineering/models/block/metal_device/ie_conveyor_vertical":
      box("#conveyor"),
    "assets/mod/models/block/painted": {
      loader: "enderio:painted_block",
      reference: "mod:stairs",
    },
    "assets/mod/models/block/stairs": box("mod:stairs"),
    "assets/mod/models/block/energy": {
      loader: "mekanism:energy_cube",
      frame: box("mod:frame").elements,
      upLEDs: box("mod:led").elements,
      upPort: box("mod:port").elements,
    },
  });
  drawMachines(pack);
  const picturesOf = (block: string, state?: Block["state"]) =>
    shownBy(pack, block, state)
      .map(({ side, picture }) => `${side} ${picture}`)
      .sort();

  assert.deepEqual(picturesOf("immersiveengineering:capacitor"), [
    "down mod:c_down_none",
    "east mod:c_side_none",
    "north mod:c_side_none",
    "south mod:c_side_none",
    "up mod:c_up_none",
    "west mod:c_side_none",
  ]);
  const belt = "immersiveengineering:block/conveyor/vertical";
  assert.deepEqual(
    picturesOf("immersiveengineering:conveyor_vertical", { facing: "west" }),
    [`up ${belt}`, `west ${belt}`],
  );
  assert.deepEqual(picturesOf("enderio:painted_stairs", { facing: "west" }), [
    "up mod:stairs",
    "west mod:stairs",
  ]);
  assert.equal(picturesOf("mod:cube").length, 6);
});

test("the glass of Applied Energistics 2 loses its frame toward more of it", () => {
  const pack = packWith({
    "assets/ae2/blockstates/quartz_glass": only("ae2:block/quartz_glass"),
    "assets/ae2/blockstates/crafting_unit": {
      variants: {
        "formed=false": { model: "ae2:block/crafting_unit" },
        "formed=true": { model: "ae2:block/crafting_unit_formed" },
      },
    },
    "assets/ae2/models/block/crafting_unit": box("mod:unit"),
    "assets/ae2/models/block/crafting_unit_formed": {},
  });
  drawMachines(pack);
  const { textures } = modelOf(pack, "ae2:block/quartz_glass");
  const frame = textures.find((texture) => typeof texture !== "string");
  const glass = "ae2:block/glass/quartz_glass_frame";

  assert.ok(typeof frame === "object");
  assert.equal(frame.alone, `${glass}1111`);
  // Glass above and to the right leaves the frame below and to the left.
  assert.equal(frame.pictures[0b0011], `${glass}1100`);
  assert.equal(frame.pictures[0b1111], `${glass}0000`);
  assert.ok(pack.drawnInCode.has(`${glass}0000`));
  const unit = shownBy(pack, "ae2:crafting_unit", { formed: true });
  assert.equal(countOf(unit, "mod:unit"), 2);
});

test("only the pack's own blocks are listed as invisible", () => {
  const pack = packWith({
    "assets/minecraft/blockstates/barrier": only("mod:block/barrier"),
  });

  assert.deepEqual(invisibleIn(pack), ["minecraft:barrier"]);
});
