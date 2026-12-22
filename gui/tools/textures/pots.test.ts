import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { after, test } from "node:test";
import { usualStateOf } from "./blockstates.ts";
import { addCrops } from "./crops.ts";
import { type Json, Pack } from "./pack.ts";
import { potsOf } from "./pots.ts";

const folder = mkdtempSync(join(tmpdir(), "pots-"));
after(() => rmSync(folder, { recursive: true }));
let folders = 0;

/** A folder with these files in it, each as JSON. */
function folderOf(files: Record<string, Json>): string {
  const home = join(folder, `${++folders}`);
  for (const [path, content] of Object.entries(files)) {
    const file = join(home, `${path}.json`);
    mkdirSync(dirname(file), { recursive: true });
    writeFileSync(file, JSON.stringify(content));
  }
  return home;
}

const plain = { variants: { "": { model: "mod:block/any" } } };
const inStates = (...states: string[]) => ({
  variants: Object.fromEntries(
    states.map((state) => [state, { model: "mod:block/any" }]),
  ),
});

function potsFor(
  blocks: Record<string, Json>,
  recipes: Record<string, Json>,
): ReturnType<typeof potsOf> {
  const files = [
    ...Object.entries(blocks).map(([id, json]) => {
      const [mod, name] = id.split(":");
      return [`assets/${mod}/blockstates/${name}`, json];
    }),
    ...Object.entries(recipes).map(([name, json]) => [
      `data/mod/recipe/botanypots/${name}`,
      json,
    ]),
  ];
  return potsOf(new Pack([folderOf(Object.fromEntries(files))]));
}

test("a soil that names a block shows only that block's top", () => {
  const { soils } = potsFor(
    { "mod:turf": inStates("snowy=false", "snowy=true"), "mod:water": plain },
    {
      turf: { type: "botanypots:block_derived_soil", block: "mod:turf" },
      bucket: {
        type: "botanypots:soil",
        input: { item: "mod:bucket" },
        display: {
          type: "botanypots:simple",
          block_state: { block: "mod:water" },
        },
      },
    },
  );

  assert.deepEqual(soils, {
    "mod:turf": { block: "mod:turf", state: { snowy: "false" }, onlyTop: true },
    "mod:bucket": { block: "mod:water", state: {} },
  });
});

test("a plant is grown, and one of two blocks has both", () => {
  const crop = (block: string, input?: string) => ({
    type: "botanypots:block_derived_crop",
    block,
    ...(input && { input: { item: input } }),
  });
  const { plants } = potsFor(
    {
      "mod:beans": inStates("age=0", "age=2", "age=10"),
      "mod:reed": inStates("half=lower", "half=upper"),
      "mod:petals": {
        multipart: [
          { when: { flower_amount: "1|2|3", facing: "north" }, apply: {} },
          { when: { OR: [{ flower_amount: 4 }] }, apply: {} },
        ],
      },
      "mod:poppy": plain,
      "minecraft:wheat": inStates("age=0", "age=7"),
    },
    {
      beans: crop("mod:beans", "mod:bean"),
      reed: crop("mod:reed"),
      petals: crop("mod:petals"),
      poppy: crop("mod:poppy"),
      wheat: crop("minecraft:wheat"),
      elsewhere: crop("other:flower"),
    },
  );

  assert.deepEqual(plants, {
    "mod:bean": [{ block: "mod:beans", state: { age: 10 } }],
    "mod:reed": [
      { block: "mod:reed", state: { half: "lower" } },
      { block: "mod:reed", state: { half: "upper" } },
    ],
    "mod:petals": [
      { block: "mod:petals", state: { flower_amount: 4, facing: "north" } },
    ],
    "mod:poppy": [{ block: "mod:poppy", state: {} }],
    "minecraft:wheat_seeds": [{ block: "minecraft:wheat", state: { age: 7 } }],
  });
});

test("a recipe says how its plant stands, and which stage is the last", () => {
  const simple = (age: string) => ({
    type: "botanypots:simple",
    block_state: { block: "mod:vine", properties: { age } },
    options: { rotation: "X_180", offset: [0, -0.3, 0], scale: [0.4, 1, 0.4] },
  });
  const { plants } = potsFor(
    { "mod:vine": inStates("age=0,lit=false", "age=6,lit=true") },
    {
      vine: {
        type: "botanypots:crop",
        input: [{ item: "mod:berry" }, { item: "mod:seed" }],
        display: {
          type: "botanypots:transitional",
          phases: [simple("0"), simple("6")],
        },
      },
    },
  );

  const vine = {
    block: "mod:vine",
    state: { age: "6", lit: "false" },
    scale: [0.4, 1, 0.4],
    lift: -0.3,
    x: 2,
  };
  assert.deepEqual(plants, { "mod:berry": [vine], "mod:seed": [vine] });
});

test("a block's usual state is off, unturned, and at the start", () => {
  const blockstate = inStates(
    "facing=east,lit=true,moisture=7,axis=x",
    "facing=north,lit=false,moisture=10,axis=y",
    "facing=south,lit=false,moisture=2,axis=z",
  );

  assert.deepEqual(usualStateOf(blockstate, { moisture: 7 }), {
    facing: "north",
    lit: "false",
    moisture: 7,
    axis: "y",
  });
  assert.equal(usualStateOf(blockstate).moisture, "2");
});

test("a pack's own crops get a stem, a gray flower, and a color", () => {
  const flower = "mysticalagriculture:block/flower_ingot";
  const crops = folderOf({
    tin: {
      type: "mysticalagriculture:resource",
      color: "#C0FFEE",
      textures: { flower },
    },
    pearl: { type: "mysticalagriculture:mob", textures: { flower } },
  });
  const pack = new Pack([
    folderOf({
      "assets/mysticalagriculture/blockstates/pearl_crop": plain,
      "data/botanypots/recipe/mod/tin": {
        type: "botanypotsmystical:mystical_crop",
        crop_id: "mysticalcustomization:tin",
      },
    }),
  ]);
  const colors = addCrops(pack, crops);

  const tin = pack.blocks.get("mysticalagriculture:tin_crop");
  assert.equal(
    tin.variants["age=6"].model,
    "mysticalagriculture:block/mystical_resource_crop_6",
  );
  assert.equal(tin.variants["age=7"].model, `${flower}_resource`);
  assert.deepEqual(pack.blocks.get("mysticalagriculture:pearl_crop"), plain);
  assert.equal(colors["mysticalagriculture:tin_crop"], 0xc0ffee);
  assert.equal("mysticalagriculture:pearl_crop" in colors, false);
  assert.deepEqual(potsOf(pack).plants, {
    "mysticalagriculture:tin_seeds": [
      { block: "mysticalagriculture:tin_crop", state: { age: 7 } },
    ],
  });
});

test("a pack without crops of its own still has the mod's colors", () => {
  const colors = addCrops(new Pack([]), join(folder, "nowhere"));
  assert.equal(colors["mysticalagriculture:fire_crop"], 0xda4d4d);
});
