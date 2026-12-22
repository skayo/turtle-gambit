import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { choicesFor } from "../../src/block-rules.ts";
import { WAYS } from "../../src/seamless.ts";
import type { Block } from "../../src/world.ts";
import { joinAthena } from "./athena.ts";
import { rulesOf } from "./blockstates.ts";
import { joinCreate } from "./create.ts";
import { stackPanes } from "./fusion.ts";
import { joinsFrom } from "./joins.ts";
import { type Model, modelOf } from "./models.ts";
import { type Json, Pack } from "./pack.ts";
import {
  fileOf,
  type Layout,
  picturesIn,
  picturesInRow,
  type Seamless,
} from "./seamless.ts";

const folder = mkdtempSync(join(tmpdir(), "seamless-"));
after(() => rmSync(folder, { recursive: true }));
let folders = 0;

/** A pack of these files, and of an empty picture for each name in them. */
function packOf(files: Record<string, Json>, textures: string[] = []): Pack {
  const home = join(folder, `${++folders}`);
  const write = (path: string, content: string) => {
    const file = join(home, "assets", path);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, content);
  };
  for (const [path, json] of Object.entries(files)) {
    write(path, JSON.stringify(json));
  }
  const named = JSON.stringify(files).matchAll(/"(\w+:[\w/]+)"/g);
  for (const texture of [...textures, ...[...named].map(([, id = ""]) => id)]) {
    write(texture.replace(":", "/textures/").concat(".png"), "");
  }
  return new Pack([home]);
}

const WHOLE = { from: [0, 0, 0], to: [16, 16, 16] };
const cube = (texture: string, more: Json = {}) => ({
  elements: [
    {
      ...WHOLE,
      faces: {
        north: { texture: "a:block/other" },
        south: { texture: "#all" },
        up: { texture: "#all" },
      },
    },
  ],
  textures: { all: texture },
  ...more,
});

function seamlessOn(model: Model, side: string): Seamless | undefined {
  const [, tile = -1] =
    model.boxes.flatMap(({ faces }) => faces).find(([name]) => name === side) ??
    [];
  const picture = model.textures[tile];
  return typeof picture === "object" ? picture : undefined;
}

/** Which picture of a file shows, for the bits of the places that it joins. */
function pieceFor(layout: Layout, way: number): string {
  const pictures = picturesIn("a:x", layout);
  const i = pictures.length === 16 ? way : WAYS.indexOf(way);
  const { x, y, across } = fileOf(pictures[i] ?? "").piece ?? {};
  return `${x},${y} of ${across}`;
}

test("each layout keeps the pictures where its mod does", () => {
  const [top, right, bottom, left] = [1, 2, 4, 8];
  const sides = top | right | bottom | left;
  const [topRight, topLeft] = [16, 128];

  assert.equal(pieceFor("full", 0), "0,0 of 8");
  assert.equal(pieceFor("full", 0xff), "2,2 of 8");
  assert.equal(pieceFor("full", sides), "1,4 of 8");
  assert.equal(pieceFor("full", top | right), "4,1 of 8");
  assert.equal(pieceFor("full", top | right | topRight), "1,3 of 8");
  assert.equal(pieceFor("simple", sides), "1,0 of 4");
  assert.equal(pieceFor("horizontal", right | top), "1,0 of 4");
  assert.equal(pieceFor("vertical", right | top), "0,3 of 1");
  assert.equal(pieceFor("optifine", 0xff), "2,2 of 12");
  assert.equal(pieceFor("optifine", sides | topRight), "8,0 of 12");
  assert.equal(pieceFor("createAllAround", 0xff), "6,6 of 8");
  assert.equal(pieceFor("createAllAround", top | left | topLeft), "4,1 of 8");
  assert.equal(pieceFor("createSideways", left | right), "1,0 of 2");
  assert.equal(pieceFor("createUpright", top | left), "1,0 of 2");
  assert.equal(pieceFor("createRectangle", sides), "2,1 of 4");
});

test("a picture that is all of its file is no piece of one", () => {
  assert.deepEqual(fileOf("a:block/x"), { texture: "a:block/x" });
  assert.deepEqual(fileOf(picturesInRow("a:block/x")[3] ?? ""), {
    texture: "a:block/x",
    piece: { x: 3, y: 0, across: 5 },
  });
});

test("Fusion's rules say what joins, one inside another", () => {
  const slab = {
    type: "fusion:match_state",
    block: "a:slab",
    properties: { type: ["top", "double"] },
  };
  const rule = {
    type: "or",
    predicates: [
      { type: "is_same_block" },
      { type: "or", predicates: [slab] },
      {
        type: "and",
        predicates: [slab, { type: "is_direction", directions: ["top_left"] }],
      },
      { type: "and", predicates: [slab, { type: "false" }] },
    ],
  };
  const top = { block: "a:slab", when: { type: "top|double" } };

  assert.deepEqual(joinsFrom(rule), {
    any: [{ same: [] }, top, { every: [top, { toward: 0b10000000 }] }],
  });
  const not = { type: "not", predicate: { type: "is_same_state" } };
  assert.deepEqual(joinsFrom(not), { not: "same state" });
});

test("a model of Fusion joins as it says, or else as its picture does", () => {
  const notes = (more: Json) => ({
    fusion: { type: "connecting", layout: "pieced", ...more },
  });
  const byKey = {
    down: { type: "is_same_block" },
    all: "#down",
    default: { type: "false" },
  };
  const pack = packOf({
    "a/textures/block/x.png.mcmeta": notes({}),
    "a/textures/block/never.png.mcmeta": notes({
      connections: { type: "false" },
    }),
    "a/models/block/usual.json": cube("a:block/x"),
    "a/models/block/never.json": cube("a:block/never"),
    "a/models/block/told.json": cube("a:block/never", {
      connections: [{ type: "is_same_block" }],
    }),
    "a/models/block/by_key.json": cube("a:block/never", { connections: byKey }),
  });
  const joinsOf = (name: string) =>
    seamlessOn(modelOf(pack, `a:block/${name}`), "south")?.joins;

  assert.equal(joinsOf("usual"), "same state");
  assert.equal(joinsOf("never"), undefined);
  assert.deepEqual(joinsOf("told"), { same: [] });
  assert.deepEqual(joinsOf("by_key"), { same: [] });
});

test("Fusion's fix hides the edges between panes", () => {
  const pack = packOf({
    "a/fusion/model_modifiers/blocks/fix.json": {
      pane_culling_fix: true,
      targets: ["a:pane", "b:not_here"],
    },
    "a/blockstates/pane.json": { variants: { "": { model: "a:block/x" } } },
    "a/models/block/x.json": cube("a:block/x"),
  });
  stackPanes(pack);
  const [model = ""] = rulesOf(pack.blocks.get("a:pane")).models;
  const [box] = modelOf(pack, model).boxes;

  assert.deepEqual(
    box?.faces.map(([side, , hiddenFrom]) => [side, hiddenFrom]),
    [
      ["up", "up"],
      ["north", null],
      ["south", null],
    ],
  );
});

test("CTM keeps the other pictures in a second file, or goes by another", () => {
  const both = { any: [{ block: "a:wall" }, { block: "a:valve" }] };
  const extra = { connect_to: both.any };
  const pack = packOf(
    {
      "a/textures/block/x.png.mcmeta": {
        ctm: { type: "CTM", textures: ["a:ctm/x"], extra },
      },
      "a/textures/block/y.png.mcmeta": {
        ctm: { type: "CTM", proxy: "a:ctm/y_full" },
      },
      "a/textures/ctm/y_full.png.mcmeta": {
        ctm: { type: "ctm:optifine_full", extra: { connect_inside: true } },
      },
      "a/models/block/x.json": cube("a:block/x"),
      "a/models/block/y.json": cube("a:block/y"),
    },
    ["a:ctm/x", "a:ctm/y_full"],
  );
  const inTwo = seamlessOn(modelOf(pack, "a:block/x"), "south");
  const inOther = seamlessOn(modelOf(pack, "a:block/y"), "south");

  assert.deepEqual(inTwo, {
    alone: "a:block/x",
    pictures: [
      "a:block/x",
      "a:ctm/x#0,0/2",
      "a:ctm/x#1,0/2",
      "a:ctm/x#0,1/2",
      "a:ctm/x#1,1/2",
    ],
    joins: { uncovered: both },
  });
  assert.equal(inOther?.alone, "a:ctm/y_full#0,0/12");
  assert.equal(inOther?.pictures.length, WAYS.length);
  assert.equal(inOther?.joins, "same state");
});

/** The models of a block in a state, once Athena's code has made them. */
function madeByAthena(pack: Pack, block: Block): Model[] {
  joinAthena(pack);
  const { rules, models } = rulesOf(pack.blocks.get(block.name));
  const choices = choicesFor(rules, block.state);
  return choices.map(([choice]) =>
    modelOf(pack, models[choice?.model ?? -1] ?? ""),
  );
}

test("Athena's cubes join by the pictures of each side", () => {
  const pieces = {
    particle: "a:block/alone",
    empty: "a:block/all",
    vertical: "a:block/upright",
    horizontal: "a:block/sideways",
    center: "a:block/corner",
  };
  const pack = packOf({
    "a/blockstates/x.json": {
      "athena:loader": "athena:ctm",
      ctm_textures: { default: pieces, up: "a:block/top" },
    },
    "minecraft/models/block/cube.json": {
      elements: [
        {
          ...WHOLE,
          faces: { south: { texture: "#south" }, up: { texture: "#up" } },
        },
      ],
    },
  });
  const [model] = madeByAthena(pack, { name: "a:x", state: {} });
  assert.ok(model);

  const names = ["alone", "all", "upright", "sideways", "corner"];
  assert.deepEqual(
    seamlessOn(model, "south")?.pictures,
    names.map((name) => `a:block/${name}`),
  );
  assert.equal(seamlessOn(model, "up")?.alone, "a:block/top");
});

test("Athena's pillars have their top in the north or in the west", () => {
  const pack = packOf({
    "a/blockstates/x.json": {
      "athena:loader": "athena:pillar",
      ctm_textures: {
        particle: "a:end",
        self: "a:self",
        top: "a:top",
        center: "a:center",
        bottom: "a:bottom",
      },
    },
  });
  const turnsOf = (axis: string) => {
    const [model] = madeByAthena(pack, { name: "a:x", state: { axis } });
    const faces = model?.boxes.flatMap((box) => box.faces) ?? [];
    return Object.fromEntries(
      faces
        .filter(([, tile]) => typeof model?.textures[tile] === "object")
        .map(([side, , , , turns]) => [side, turns]),
    );
  };

  assert.deepEqual(turnsOf("y"), { north: 0, east: 0, south: 0, west: 0 });
  assert.deepEqual(turnsOf("z"), { up: 0, east: 1, down: 2, west: 3 });
  assert.deepEqual(turnsOf("x"), { north: 1, up: 3, down: 3, south: 3 });

  const [model] = madeByAthena(pack, { name: "a:x", state: { axis: "y" } });
  assert.ok(model);
  const { pictures } = seamlessOn(model, "south") as Seamless;
  const [above, below] = [1, 4];
  assert.deepEqual(
    [0, above, below, above | below].map((way) => pictures[way]),
    ["a:self", "a:bottom", "a:top", "a:center"],
  );
});

test("Athena's panes join where they go straight on", () => {
  const arm = (side: string, name: string) => ({
    when: { [side]: "true" },
    apply: { model: `minecraft:block/glass_pane_${name}` },
  });
  const pane = {
    elements: [{ ...WHOLE, faces: { south: { texture: "#pane" } } }],
  };
  const pack = packOf({
    "minecraft/blockstates/glass_pane.json": {
      multipart: [
        { apply: { model: "minecraft:block/glass_pane_post" } },
        arm("north", "side"),
        arm("south", "side_alt"),
      ],
    },
    "minecraft/models/block/template_glass_pane_post.json": pane,
    "minecraft/models/block/template_glass_pane_side.json": pane,
    "minecraft/models/block/template_glass_pane_side_alt.json": pane,
    "a/blockstates/x.json": {
      "athena:loader": "athena:pane_ctm",
      ctm_textures: { particle: "a:alone", empty: "a:all" },
    },
  });
  const joinsOf = (state: Block["state"]) =>
    madeByAthena(pack, { name: "a:x", state }).map(
      (model) => seamlessOn(model, "south")?.joins,
    );

  const straight = { same: ["north", "south"] };
  assert.deepEqual(joinsOf({ north: true, south: false }), [
    undefined,
    undefined,
  ]);
  assert.deepEqual(joinsOf({ north: true, south: true }), [
    undefined,
    straight,
    straight,
  ]);
});

test("Create's blocks join by the pictures that its code names", () => {
  const casing = "create:block/copper_casing";
  const glass = "create:block/palettes/framed_glass";
  const pane = "create:horizontal_framed_glass_pane";
  const inOne = (model: string) => ({ variants: { "": { model } } });
  const pack = packOf(
    {
      "create/blockstates/copper_casing.json": inOne("create:block/casing"),
      "create/blockstates/horizontal_framed_glass_pane.json":
        inOne("create:block/pane"),
      "create/blockstates/shaft.json": inOne("create:block/casing"),
      "create/models/block/casing.json": cube(casing),
      "create/models/block/pane.json": cube(glass),
    },
    [
      `${casing}_connected`,
      `${glass}_connected`,
      "create:block/palettes/horizontal_framed_glass_connected",
    ],
  );
  joinCreate(pack);
  const on = (block: string, side: string) => {
    const [model = ""] = rulesOf(pack.blocks.get(block)).models;
    return seamlessOn(modelOf(pack, model), side);
  };

  assert.deepEqual(on("create:copper_casing", "south"), {
    alone: casing,
    pictures: picturesIn(`${casing}_connected`, "createAllAround"),
    joins: { uncovered: { same: [] } },
  });
  assert.deepEqual(on(pane, "south"), {
    alone: glass,
    pictures: picturesIn(
      "create:block/palettes/horizontal_framed_glass_connected",
      "createSideways",
    ),
    joins: { same: [] },
  });
  assert.equal(on(pane, "up")?.pictures.length, WAYS.length);
  assert.equal(on("create:copper_casing", "north"), undefined);
  assert.equal(on("create:shaft", "south"), undefined);
});
