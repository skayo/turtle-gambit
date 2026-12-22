import assert from "node:assert/strict";
import { test } from "node:test";
import { choicesFor } from "../../src/block-rules.ts";
import {
  CLEAR,
  HOLES,
  OPAQUE,
  plainBox,
  type Quad,
  quadsOf,
  WHITE,
  WHOLE_BLOCK,
} from "../../src/shape.ts";
import type { Block } from "../../src/world.ts";
import { rulesOf } from "./blockstates.ts";
import { cloud } from "./cloud.ts";
import { blocksDrawnInCode } from "./drawn-in-code.ts";
import { joinCables, joinPipes, networkOf } from "./joining.ts";
import { layersOf, liquidOf, modelOf } from "./models.ts";
import type { Pack } from "./pack.ts";
import { FLECK, packOf, pngOf, ROCK } from "./pack-of.ts";
import {
  coloredIn,
  decode,
  framesOf,
  isGray,
  type Picture,
  seeThrough,
  squareOf,
  toTile,
} from "./tile.ts";

function pixel({ width, data }: Picture, x: number, y: number): number[] {
  return [...data.subarray((y * width + x) * 4, (y * width + x) * 4 + 3)];
}

const model = (name: string) => `assets/mod/models/block/${name}`;

/** A pack whose blocks have no model files, only pictures. */
function packOfBlocks(blocks: string[], textures: string[]): Pack {
  const files = blocks.map((block) => [
    `assets/mod/blockstates/${block}`,
    { variants: {} },
  ]);
  return packOf(Object.fromEntries(files), textures);
}

/** The faces of a block that the game draws in code. */
function facesOf(pack: Pack, name: string, state: Block["state"]): Quad[] {
  const blockstate = blocksDrawnInCode(pack).get(name) ?? assert.fail();
  const { rules, models } = rulesOf(blockstate);
  return choicesFor(rules, state).flatMap(([choice]) => {
    const model = modelOf(pack, models[choice?.model ?? -1] ?? "");
    const parts = [...model.boxes, ...(model.patches ?? [])];
    return quadsOf(parts, [WHITE], choice);
  });
}

/** How far each end of some faces is from the middle of the block, in pixels. */
function reachOf(quads: readonly Quad[], axis: 0 | 1 | 2): [number, number] {
  const ends = quads.flatMap(({ corners }) =>
    corners.map((corner) => Math.round((corner[axis] - 0.5) * 160) / 10),
  );
  return [Math.min(...ends), Math.max(...ends)];
}

test("a model takes its shape and its pictures from its parents", () => {
  const pack = packOf(
    {
      [model("oven")]: {
        parent: "mod:block/box",
        textures: { lid: "mod:block/lid", front: "mod:block/door" },
      },
      [model("box")]: {
        textures: { front: "mod:block/missing" },
        elements: [
          {
            from: [0, 0, 0],
            to: [16, 8, 16],
            faces: {
              up: { texture: "#lid", uv: [0, 0, 8, 8], rotation: 90 },
              north: { texture: "#front", cullface: "north", tintindex: 0 },
              south: { texture: "#nowhere" },
            },
          },
        ],
      },
    },
    ["block/lid", "block/door"],
  );

  assert.deepEqual(modelOf(pack, "mod:block/oven"), {
    textures: ["mod:block/lid", "mod:block/door"],
    boxes: [
      {
        from: [0, 0, 0],
        to: [16, 8, 16],
        faces: [
          ["up", 0, null, false, 1, 0, 0, 8, 8],
          ["north", 1, "north", true, 0],
        ],
      },
    ],
  });
});

test("a face can have a color of its own, or the color of its whole box", () => {
  const glow = { color: "ff1164ff", ambient_occlusion: false };
  const side = { texture: "#all" };
  const pack = packOf(
    {
      [model("gem")]: {
        textures: { all: "mod:block/gem" },
        elements: [
          {
            from: [0, 0, 0],
            to: [16, 16, 16],
            neoforge_data: glow,
            faces: {
              up: side,
              down: { ...side, neoforge_data: { color: "80ff0000" } },
            },
          },
          { from: [0, 0, 0], to: [4, 4, 4], faces: { up: side } },
        ],
      },
    },
    ["block/gem"],
  );
  const { boxes } = modelOf(pack, "mod:block/gem");

  assert.deepEqual(
    boxes.map(({ faces }) => faces.map((face) => face[3])),
    [[0x1164ff, 0xff0000], [false]],
  );
  assert.deepEqual(
    boxes.map(({ staysBright }) => staysBright),
    [true, undefined],
  );
});

test("a block that joins up in code is a cube over the glow under it", () => {
  const joined = (textures: object) => ({
    loader: "xycraft_core:connected_textures",
    base_tint_index: 0,
    textures: { texture_single: "mod:block/frame", ...textures },
  });
  const pack = packOf(
    {
      [model("lit")]: joined({ base: "mod:block/glow" }),
      [model("plain")]: joined({}),
    },
    ["block/frame", "block/glow"],
  );
  const looksOf = (name: string) => {
    const { boxes, textures } = modelOf(pack, `mod:block/${name}`);
    return boxes
      .filter(({ faces }) => faces.length === 6)
      .map(({ faces: [face] }) => [textures[face?.[1] ?? -1], face?.[3]]);
  };

  assert.deepEqual(looksOf("lit"), [
    ["mod:block/glow", true],
    ["mod:block/frame", false],
  ]);
  assert.deepEqual(looksOf("plain"), [["mod:block/frame", false]]);
});

test("a 3D model file gives a block its pieces, each in its material", () => {
  const pack = packOf(
    {
      [model("wheel")]: {
        loader: "neoforge:obj",
        model: "mod:models/block/wheel.obj",
        flip_v: true,
        textures: { rim: "mod:block/rim" },
        visibility: { Axle: false },
      },
      "assets/mod/models/block/wheel.obj": `
        # a comment
        mtllib wheel.mtl
        o Rim
        v 0 0 0
        v 1 0 0
        v 1 1 0
        v 0 1 0
        vt 0 0.25
        vt 1 0.25
        vt 1 1
        usemtl Iron
        f 1/1/1 4/2/1 3/3/1 2/2/1
        usemtl Glass
        f -4/-3 -3/-2 -2/-1
        usemtl Lost
        f 1/1 2/2 3/3
        o Axle
        usemtl Iron
        f 1/1 2/2 3/3`,
      "assets/mod/models/block/wheel.mtl": `
        newmtl Iron
        Kd 1.0 1.0 1.0
        map_Kd #rim
        forge_TintIndex 0
        newmtl Glass
        Kd 1.0 0.0 0.2
        map_Kd mod:block/pane`,
    },
    ["block/rim", "block/pane"],
  );
  const { boxes, patches, textures } = modelOf(pack, "mod:block/wheel");

  assert.deepEqual(boxes, []);
  assert.deepEqual(textures, ["mod:block/rim", "mod:block/pane"]);
  assert.deepEqual(patches, [
    {
      corners: [
        [0, 0, 0],
        [0, 1, 0],
        [1, 1, 0],
        [1, 0, 0],
      ],
      uv: [
        [0, 0.75],
        [1, 0.75],
        [1, 0],
        [1, 0.75],
      ],
      tile: 0,
      tint: true,
    },
    {
      corners: [
        [0, 0, 0],
        [1, 0, 0],
        [1, 1, 0],
      ],
      uv: [
        [0, 0.75],
        [1, 0.75],
        [1, 0],
      ],
      tile: 1,
      tint: 0xff0033,
    },
  ]);
});

test("a model can put boxes and 3D model files together", () => {
  const pack = packOf(
    {
      [model("mill")]: {
        loader: "neoforge:composite",
        children: {
          frame: {
            textures: { all: "mod:block/frame" },
            elements: [
              {
                from: [0, 0, 0],
                to: [4, 4, 4],
                faces: { up: { texture: "#all" } },
              },
            ],
          },
          sail: {
            loader: "neoforge:obj",
            model: "mod:models/block/sail.obj",
            textures: { cloth: "mod:block/cloth" },
          },
        },
      },
      "assets/mod/models/block/sail.obj":
        "mtllib sail.mtl\nv 0 0 0\nv 1 0 0\nv 1 1 0\nusemtl Cloth\nf 1 2 3",
      "assets/mod/models/block/sail.mtl": "newmtl Cloth\nmap_Kd #cloth",
    },
    ["block/frame", "block/cloth"],
  );
  const { boxes, patches, textures } = modelOf(pack, "mod:block/mill");

  assert.equal(textures[boxes[0]?.faces[0]?.[1] ?? -1], "mod:block/frame");
  assert.equal(textures[patches?.[0]?.tile ?? -1], "mod:block/cloth");
});

test("a cable is its middle, with an arm in its color where it joins", () => {
  const folder = "assets/refinedstorage";
  const pack = packOf(
    {
      [`${folder}/blockstates/red_cable`]: {
        variants: { "": { model: "refinedstorage:block/cable/red" } },
      },
      [`${folder}/blockstates/red_importer`]: {
        multipart: [
          { apply: { model: "refinedstorage:block/cable/red" } },
          { when: { direction: "up" }, apply: { model: "mod:block/end" } },
        ],
      },
      [`${folder}/models/block/cable/red`]: {
        loader: "refinedstorage:cable",
        color: "red",
      },
      [`${folder}/models/block/cable/core/red`]: {
        textures: { cable: "mod:block/red" },
        elements: [
          {
            from: [6, 6, 6],
            to: [10, 10, 10],
            faces: { up: { texture: "#cable" } },
          },
        ],
      },
    },
    ["block/red"],
  );
  joinCables(pack);
  const [middle] = modelOf(pack, "refinedstorage:block/cable/red").boxes;
  const partsOf = (block: string, state: Block["state"]) => {
    const { rules, models } = rulesOf(pack.blocks.get(block));
    return choicesFor(rules, state).map(([choice]) => [
      models[choice?.model ?? -1]?.replace("refinedstorage:block/cable/", ""),
      choice?.x ?? 0,
    ]);
  };

  assert.deepEqual(middle?.from, [6, 6, 6]);
  assert.deepEqual(partsOf("refinedstorage:red_cable", {}), [["red", 0]]);
  assert.deepEqual(
    partsOf("refinedstorage:red_importer", {
      direction: "up",
      joined_down: true,
    }),
    [
      ["red", 0],
      ["mod:block/end", 0],
      ["extension/red", 1],
    ],
  );
});

test("a pipe has an arm to each side it's open to, and a casing at a junction", () => {
  const pack = packOf(
    {
      "assets/create/blockstates/fluid_pipe": {
        multipart: [{ apply: { model: "core" } }],
      },
    },
    [],
  );
  joinPipes(pack);
  const { rules, models } = rulesOf(pack.blocks.get("create:fluid_pipe"));
  const partsOf = (...open: string[]) => {
    const state = Object.fromEntries(open.map((side) => [side, true]));
    return choicesFor(rules, state).map(([choice]) =>
      models[choice?.model ?? -1]?.replace(/^\w+:(block\/fluid_pipe\/)?/, ""),
    );
  };

  const [up, east, west] = ["up", "east", "west"].map((s) => `connection/${s}`);
  assert.deepEqual(partsOf("up", "west"), ["core", up, west]);
  assert.deepEqual(partsOf("up", "north", "west").includes("casing"), false);
  assert.deepEqual(partsOf("up", "east", "west"), [
    "core",
    up,
    east,
    west,
    "casing",
  ]);
});

test("the blocks of a network join up, whoever adds them", () => {
  const networkOfAll = (...blocks: string[]) => [
    ...new Set(blocks.map(networkOf)),
  ];

  assert.deepEqual(
    networkOfAll(
      "refinedstorage:cable",
      "refinedstorage:disk_drive",
      "refinedstorage_mekanism_integration:64b_chemical_storage_block",
      "extrastorage:block_256k",
      "advancedperipherals:rs_bridge",
    ),
    ["refinedstorage"],
  );
  assert.deepEqual(
    networkOfAll(
      "refinedstorage:machine_casing",
      "refinedstorage:creative_portable_grid",
      "ae2:quartz_glass",
      "mekanism:steel_casing",
      "minecraft:chest",
    ),
    [undefined],
  );
  assert.deepEqual(networkOfAll("ae2:cable_bus", "ae2:64k_crafting_storage"), [
    "ae2",
  ]);
});

test("a pipe joins those of its kind, of any tier", () => {
  assert.equal(
    networkOf("mekanism:basic_universal_cable"),
    networkOf("mekanism:ultimate_universal_cable"),
  );
  assert.equal(
    networkOf("mekanism:restrictive_transporter"),
    networkOf("mekanism:elite_logistical_transporter"),
  );
  assert.notEqual(
    networkOf("mekanism:basic_universal_cable"),
    networkOf("mekanism:basic_mechanical_pipe"),
  );
  assert.notEqual(
    networkOf("moderndynamics:item_pipe"),
    networkOf("moderndynamics:fluid_pipe"),
  );
});

test("a picture that a mod's code draws counts as one of the pack's", () => {
  const pack = packOf({}, ["block/frame"]);
  pack.drawnInCode.set("mod:block/cloud", cloud());

  assert.equal(pack.hasTexture("mod:block/cloud"), true);
  assert.deepEqual(
    [...pack.textures(["mod:block/cloud", "mod:block/frame"]).keys()],
    ["mod:block/frame"],
  );
});

test("a cloud goes on past its edges", () => {
  const picture = cloud();
  const { width, height } = picture;
  const steps = Array.from({ length: height }, (_, y) => {
    const [first = 0] = pixel(picture, 0, y);
    const [last = 0] = pixel(picture, width - 1, y);
    return Math.abs(first - last);
  });

  assert.ok(Math.max(...steps) < 40);
  assert.equal(isGray(picture), true);
});

test("a block that only code can draw is a cube in the picture it breaks into", () => {
  const pack = packOf(
    { [model("goo")]: { textures: { particle: "mod:block/goo" } } },
    ["block/goo"],
  );

  assert.deepEqual(modelOf(pack, "mod:block/goo"), {
    boxes: [plainBox(...WHOLE_BLOCK)],
    textures: ["mod:block/goo"],
  });
});

test("a model whose pictures are missing has no shape", () => {
  const pack = packOf({ [model("lost")]: { parent: "mod:block/gone" } }, []);

  assert.deepEqual(modelOf(pack, "mod:block/lost").boxes, []);
});

test("a model that a mod puts together is all of its parts", () => {
  const part = (texture: string) => ({
    textures: { all: texture },
    elements: [
      { from: [0, 0, 0], to: [4, 4, 4], faces: { up: { texture: "#all" } } },
    ],
  });
  const pack = packOf(
    {
      [model("pipe")]: {
        loader: "mod:pipe",
        core: "mod:block/core",
        ends: part("mod:block/end"),
        self: "mod:block/pipe",
        size: 3,
      },
      [model("core")]: part("mod:block/core"),
    },
    ["block/core", "block/end"],
  );
  const { boxes, textures } = modelOf(pack, "mod:block/pipe");

  assert.deepEqual(textures, ["mod:block/core", "mod:block/end"]);
  assert.deepEqual(
    boxes.map(({ faces }) => faces[0]?.[1]),
    [0, 1],
  );
});

test("blocks of one kind share their rules", () => {
  const lamp = (name: string) => ({
    variants: {
      "lit=false": { model: name, y: 270, uvlock: true },
      "lit=true": [{ model: `mod:${name}_on`, weight: 2 }, { model: name }],
    },
  });
  const red = rulesOf(lamp("red"));
  const blue = rulesOf(lamp("blue"));

  assert.deepEqual(red.models, ["minecraft:red", "mod:red_on"]);
  assert.deepEqual(red.rules, blue.rules);
  assert.deepEqual(red.rules, {
    variants: [
      {
        state: "lit=false",
        choices: [{ model: 0, y: 3, keepsPictureUpright: true }],
      },
      {
        state: "lit=true",
        choices: [{ model: 1, weight: 2 }, { model: 0 }],
      },
    ],
  });
});

test("a chest's latch is on the side it faces", () => {
  const latchOf = (facing: string) =>
    facesOf(packOf({}, []), "minecraft:chest", {
      type: "single",
      facing,
    }).slice(-6);

  assert.deepEqual(reachOf(latchOf("north"), 2), [-8, -7]);
  assert.deepEqual(reachOf(latchOf("south"), 2), [7, 8]);
  assert.deepEqual(reachOf(latchOf("west"), 0), [-8, -7]);
  assert.deepEqual(reachOf(latchOf("east"), 0), [7, 8]);
});

test("a sign hangs flat on the block behind it", () => {
  const pack = packOfBlocks(["ash_wall_sign"], ["entity/signs/ash"]);
  const signOf = (facing: string) =>
    facesOf(pack, "mod:ash_wall_sign", { facing, waterlogged: false });

  assert.deepEqual(reachOf(signOf("south"), 2), [-7.7, -6.3]);
  assert.deepEqual(reachOf(signOf("north"), 2), [6.3, 7.7]);
  assert.deepEqual(reachOf(signOf("east"), 0), [-7.7, -6.3]);
  assert.deepEqual(reachOf(signOf("west"), 0), [6.3, 7.7]);
  assert.deepEqual(reachOf(signOf("west"), 1), [-3.7, 4.3]);
});

test("a standing sign turns in 16 steps, from south by way of west", () => {
  const pack = packOfBlocks(["ash_sign"], ["entity/signs/ash"]);
  const headingOf = (rotation: number) => {
    const faces = facesOf(pack, "mod:ash_sign", { rotation });
    const front = faces.find(({ uv }) =>
      uv.every(([u, v]) => u > 0 && u < 0.42 && v > 0),
    );
    const [a, b, , d] = front?.corners ?? [];
    if (!a || !b || !d) return undefined;
    const [up, east, south] = [b[1] - a[1], d[0] - a[0], d[2] - a[2]];
    const degrees = (Math.atan2(-up * south, -up * east) * 180) / Math.PI;
    return (Math.round(degrees * 10) / 10 + 360) % 360;
  };

  assert.deepEqual(
    [0, 1, 2, 3, 4, 8, 13].map(headingOf),
    [0, 22.5, 45, 67.5, 90, 180, 292.5],
  );
});

test("a bed stands on four legs, with its head where it faces", () => {
  const pack = packOfBlocks(["plum_bed"], ["entity/bed/plum"]);
  const partOf = (part: string) =>
    facesOf(pack, "mod:plum_bed", { facing: "east", part });
  const legsOf = (part: string) => partOf(part).slice(6);

  assert.deepEqual(reachOf(partOf("head"), 1), [-8, 1]);
  assert.deepEqual(reachOf(legsOf("head"), 1), [-8, -5]);
  assert.deepEqual(reachOf(legsOf("head"), 0), [5, 8]);
  assert.deepEqual(reachOf(legsOf("foot"), 0), [-8, -5]);
  assert.deepEqual(reachOf(legsOf("foot"), 2), [-8, 8]);
});

test("the icon of a bed shows both of its blocks", () => {
  const pack = packOfBlocks(["plum_bed"], ["entity/bed/plum"]);
  const { icon } = blocksDrawnInCode(pack).get("mod:plum_bed");
  const turn = { x: icon.x / 90, y: icon.y / 90 };
  const quads = quadsOf(modelOf(pack, icon.model).boxes, [WHITE], turn);
  const [start, end] = reachOf(quads, 0);

  assert.equal(end - start, 32);
});

test("a banner reaches two blocks up from the floor, and one down a wall", () => {
  const pack = packOfBlocks(["red_banner", "red_wall_banner"], []);
  const standing = facesOf(pack, "mod:red_banner", { rotation: 0 });
  const hanging = facesOf(pack, "mod:red_wall_banner", { facing: "south" });

  assert.deepEqual(reachOf(standing, 1), [-8, 21.3]);
  assert.deepEqual(reachOf(hanging, 1), [-21, 5.7]);
  assert.deepEqual(reachOf(hanging, 2), [-7.7, -5.7]);
});

test("only the cloth of a banner is colored in", () => {
  const { rules, models } = rulesOf(
    blocksDrawnInCode(packOfBlocks(["red_banner"], [])).get("mod:red_banner"),
  );
  assert.ok("variants" in rules);
  const { boxes, textures } = modelOf(packOf({}, []), models[0] ?? "");
  const looks = boxes.map(({ faces: [face] }) => [
    textures[face?.[1] ?? -1],
    face?.[3],
  ]);

  assert.deepEqual(looks, [
    ["minecraft:entity/banner/base", true],
    ["minecraft:entity/banner_base", false],
    ["minecraft:entity/banner_base", false],
  ]);
});

test("a head lies in the middle of the floor, or hangs on a wall", () => {
  const pack = packOf(
    {
      "assets/minecraft/blockstates/zombie_head": {},
      "assets/minecraft/blockstates/skeleton_wall_skull": {},
    },
    [],
  );
  const lying = facesOf(pack, "minecraft:zombie_head", { rotation: 4 });
  const hanging = facesOf(pack, "minecraft:skeleton_wall_skull", {
    facing: "east",
  });

  assert.deepEqual(reachOf(lying, 0), [-4, 4]);
  assert.deepEqual(reachOf(lying, 1), [-8, 0]);
  assert.deepEqual(reachOf(hanging, 0), [-8, 0]);
  assert.deepEqual(reachOf(hanging, 1), [-4, 4]);
});

test("a piglin's ears lean away from its head", () => {
  const pack = packOf(
    {
      "assets/minecraft/blockstates/piglin_head": {},
      "assets/minecraft/blockstates/piglin_wall_head": {},
    },
    [],
  );
  const lying = facesOf(pack, "minecraft:piglin_head", { rotation: 0 });
  const askew = facesOf(pack, "minecraft:piglin_head", { rotation: 2 });
  const hanging = facesOf(pack, "minecraft:piglin_wall_head", {
    facing: "north",
  });
  const [from, to] = reachOf(lying, 0);

  // Without its ears, it's 10 pixels wide.
  assert.ok(to > 7.5 && to < 9, `${to}`);
  assert.equal(from, -to);
  assert.deepEqual(reachOf(lying, 1), [-8, 0]);
  // Halfway to the next side, it reaches equally far both ways.
  assert.deepEqual(reachOf(askew, 0), reachOf(askew, 2));
  assert.deepEqual(reachOf(hanging, 1), [-4, 4]);
  assert.deepEqual(reachOf(hanging, 0), [from, to]);
});

test("a dragon's head is larger than its block, with an open mouth", () => {
  const pack = packOf({ "assets/minecraft/blockstates/dragon_head": {} }, []);
  const faces = facesOf(pack, "minecraft:dragon_head", { rotation: 0 });
  const jaw = faces.slice(-6);

  assert.deepEqual(reachOf(faces, 2), [-18, 4.5]);
  assert.deepEqual(reachOf(faces.slice(0, -6), 0), [-6, 6]);
  const [bottom, top] = reachOf(jaw, 1);
  const [front, back] = reachOf(jaw, 2);
  assert.ok(top - bottom > 3 && back - front < 12.6);
  assert.ok(top - bottom > 5, "it hangs down at the front");
});

test("a block that only code can draw can take its whole picture unfolded", () => {
  const pack = packOf(
    {
      "assets/minecraft/blockstates/conduit": {},
      "assets/minecraft/blockstates/decorated_pot": {},
      "assets/powah/blockstates/reactor_nitro": {},
    },
    [],
  );
  pack.hasTexture = () => true;
  const conduit = facesOf(pack, "minecraft:conduit", {});
  const pot = facesOf(pack, "minecraft:decorated_pot", {});
  const reactor = facesOf(pack, "powah:reactor_nitro", {});
  const across = (quads: readonly Quad[]) => [
    ...new Set(quads.flatMap(({ uv }) => uv.map(([u]) => u))),
  ];

  assert.deepEqual(reachOf(conduit, 1), [-3, 3]);
  assert.deepEqual(
    across(conduit).sort(),
    [0, 6, 12, 18, 24].map((pixel) => pixel / 32),
  );
  assert.deepEqual(reachOf(pot, 0), [-7, 7]);
  assert.deepEqual(reachOf(pot, 1), [-8, 11.9]);
  assert.deepEqual(reachOf(reactor, 1), [-8, 8]);
  assert.equal(Math.max(...across(reactor)), 1);
});

test("a block that is only called a sign keeps its own model", () => {
  const blocks = blocksDrawnInCode(
    packOfBlocks(["ash_sign", "neon_sign"], ["entity/signs/ash"]),
  );

  assert.equal(blocks.has("mod:ash_sign"), true);
  assert.equal(blocks.has("mod:neon_sign"), false);
});

test("an Ender Storage chest has the shape of a chest and its own picture", () => {
  const pack = packOf({}, []);
  const shapeOf = (block: string) => {
    const { models } = rulesOf(blocksDrawnInCode(pack).get(block));
    return modelOf(pack, models[0] ?? "");
  };
  const { boxes, textures } = shapeOf("enderstorage:ender_chest");

  assert.deepEqual(boxes, shapeOf("minecraft:ender_chest").boxes);
  assert.deepEqual(textures, ["enderstorage:enderchest"]);
});

test("a chest with metal on it is a chest in wood, and again in the metal", () => {
  const pack = packOf({}, []);
  const halfOf = (block: string) => {
    const { rules, models } = rulesOf(blocksDrawnInCode(pack).get(block));
    const [[half] = []] = choicesFor(rules, { type: "left", facing: "north" });
    return modelOf(pack, models[half?.model ?? -1] ?? "");
  };
  const { boxes, textures } = halfOf("sophisticatedstorage:gold_chest");
  const placesOf = (list: typeof boxes) =>
    list.map(({ from, to }) => [from, to]);
  const plain = placesOf(halfOf("minecraft:chest").boxes);

  assert.deepEqual(textures, [
    "sophisticatedstorage:entity/chest/left_spruce",
    "sophisticatedstorage:entity/chest/left_gold_tier",
  ]);
  assert.deepEqual(placesOf(boxes), [...plain, ...plain]);
  assert.deepEqual(
    boxes.map(({ faces }) => faces[0]?.[1]),
    [0, 0, 0, 1, 1, 1],
  );
});

test("a shulker box with metal on it opens the way it faces", () => {
  const pack = packOf({}, []);
  const box = "sophisticatedstorage:iron_shulker_box";
  const lidOf = (facing: string) => facesOf(pack, box, { facing }).slice(0, 6);

  assert.deepEqual(reachOf(lidOf("up"), 1), [-4, 8]);
  assert.deepEqual(reachOf(lidOf("east"), 0), [-4, 8]);
});

test("a barrel is wood with metal on it, and takes the rest from its parent", () => {
  const pack = packOf(
    {
      [model("barrel")]: {
        loader: "sophisticatedstorage:limited_barrel",
        flat_top_model: "mod:block/flat_barrel",
        model_parts: {
          base: {
            model: "mod:block/whole",
            textures: { top: "mod:block/acacia", side: "mod:block/acacia" },
          },
          tier: {
            model: "mod:block/whole",
            textures: { top: "mod:block/nails", side: "mod:block/nails" },
          },
          locked: { model: "mod:block/whole", textures: {} },
        },
        wood_overrides: {
          spruce: {
            base: {
              textures: { top: "mod:block/spruce", side: "mod:block/spruce" },
            },
          },
        },
      },
      [model("gold_barrel_2")]: {
        loader: "sophisticatedstorage:limited_barrel",
        parent: "mod:block/barrel",
        model_parts: {
          base: {
            model: "mod:block/split",
            textures: { top: "mod:block/split_acacia" },
          },
          tier: { textures: { top: "mod:block/gold" } },
        },
        wood_overrides: {
          spruce: { base: { textures: { top: "mod:block/split_spruce" } } },
        },
      },
      [model("split")]: {
        loader: "sophisticatedstorage:simple_composite",
        parts: {
          whole: { parent: "mod:block/whole" },
          bar: { parent: "mod:block/bar" },
        },
      },
      [model("whole")]: {
        textures: { top: "mod:block/acacia" },
        elements: [
          {
            from: [0, 0, 0],
            to: [16, 15, 16],
            faces: { up: { texture: "#top" }, north: { texture: "#side" } },
          },
        ],
      },
      [model("bar")]: {
        textures: { top: "mod:block/acacia" },
        elements: [
          {
            from: [0, 15, 7],
            to: [16, 16, 9],
            faces: { up: { texture: "#top" } },
          },
        ],
      },
    },
    ["acacia", "spruce", "split_acacia", "split_spruce", "nails", "gold"].map(
      (name) => `block/${name}`,
    ),
  );
  const { boxes, textures } = modelOf(pack, "mod:block/gold_barrel_2");
  const pictures = boxes.map(({ faces }) =>
    faces.map(([, tile]) => String(textures[tile]).replace("mod:block/", "")),
  );

  assert.deepEqual(pictures, [
    ["split_spruce", "spruce"],
    ["split_spruce"],
    ["gold", "nails"],
  ]);
});

test("an item is the layers of its icon", () => {
  const layers = { layer0: "mod:item/flask", layer1: "mod:item/liquid" };
  const pack = packOf(
    { "assets/mod/models/item/potion": { textures: layers } },
    ["item/flask", "item/liquid"],
  );

  assert.deepEqual(layersOf(pack, "mod:potion"), Object.values(layers));
});

test("a picture with stray bytes after its end still reads", () => {
  const png = Buffer.concat([pngOf(16, 16, () => ROCK), Buffer.from("junk")]);

  assert.deepEqual(pixel(decode(png), 5, 5), ROCK);
});

test("a tile is as sharp as its picture, up to the widest", () => {
  const widthOf = (size: number, widest?: number) =>
    toTile(decode(pngOf(size, size, () => ROCK)), widest).width;
  const sizes = [8, 16, 32, 48, 64, 256];

  assert.deepEqual(
    sizes.map((size) => widthOf(size)),
    [16, 16, 32, 32, 64, 64],
  );
  assert.equal(widthOf(64, 16), 16);
  assert.equal(widthOf(256, 256), 256);
  assert.equal(toTile(decode(pngOf(64, 32, () => ROCK))).width, 64);
});

test("a block that joins up is drawn as it stands alone", () => {
  const colorAt = (x: number) => (x < 16 ? FLECK : ROCK);
  const joined = decode(pngOf(80, 16, colorAt));
  const fusion = { type: "connecting", layout: "pieced" };
  const [{ picture }, ...others] = framesOf(joined, { fusion });

  assert.equal(others.length, 0);
  assert.deepEqual([picture.width, picture.height], [16, 16]);
  assert.deepEqual(pixel(picture, 15, 15), FLECK);
});

test("a file holds square pictures side by side, row by row", () => {
  const file = decode(
    pngOf(32, 32, (x, y) => [Math.floor(x / 16) + 2 * Math.floor(y / 16)]),
  );
  const redOf = (x: number, y: number) => pixel(squareOf(file, x, y, 2), 0, 0);

  assert.deepEqual(redOf(1, 0), [1, 0, 0]);
  assert.deepEqual(redOf(0, 1), [2, 0, 0]);
  assert.equal(squareOf(file, 1, 1, 2).width, 16);
});

test("a picture moves through its frames as its notes say", () => {
  // Its frames are 2 across and 2 down, and each is as red as its number.
  const file = decode(
    pngOf(32, 32, (x, y) => [Math.floor(x / 16) + 2 * Math.floor(y / 16)]),
  );
  const size = { width: 16, height: 16 };
  const shown = (animation: object) =>
    framesOf(file, { animation: { ...size, ...animation } }).map(
      ({ picture, ticks }) => [pixel(picture, 15, 15)[0], ticks],
    );
  const inOrder = [
    [0, 1],
    [1, 1],
    [2, 1],
    [3, 1],
  ];

  assert.deepEqual(shown({}), inOrder);
  assert.deepEqual(shown({ frames: [] }), inOrder);
  assert.deepEqual(
    shown({ frametime: 2, frames: [3, { index: 1, time: 5 }, 3, 9] }),
    [
      [3, 2],
      [1, 5],
      [3, 2],
    ],
  );
});

test("a frame is square unless its notes give a size", () => {
  const strip = decode(pngOf(16, 48, () => ROCK));
  const sizeOf = (animation: object) => {
    const [{ picture }, ...others] = framesOf(strip, { animation });
    return [picture.width, picture.height, others.length + 1];
  };

  assert.deepEqual(sizeOf({}), [16, 16, 3]);
  assert.deepEqual(sizeOf({ width: 16, height: 24 }), [16, 24, 2]);
  assert.deepEqual(sizeOf({ width: 64, height: 64 }), [16, 48, 1]);
});

test("a liquid is known by the name of its only picture", () => {
  const block = (particle: string, more = {}) => ({
    textures: { particle: `mod:${particle}` },
    ...more,
  });
  const pack = packOf(
    {
      [model("oil")]: block("block/oil_still"),
      [model("brine")]: block("liquid/brine"),
      [model("honey")]: block("block/honey/still"),
      [model("sludge")]: block("fluid/sludge"),
      [model("sign")]: block("block/flowering_planks"),
      [model("tank")]: block("block/fluid", { elements: [{}] }),
    },
    [
      "block/oil_still",
      "block/oil_flow",
      "liquid/brine",
      "liquid/brine_flowing",
      "block/honey/still",
      "block/honey/flow",
      "fluid/sludge",
      "block/flowering_planks",
      "block/fluid",
    ],
  );
  const picturesOf = (name: string) => liquidOf(pack, `mod:block/${name}`);

  assert.deepEqual(picturesOf("oil"), {
    still: "mod:block/oil_still",
    flowing: "mod:block/oil_flow",
  });
  assert.equal(picturesOf("brine")?.flowing, "mod:liquid/brine_flowing");
  assert.equal(picturesOf("honey")?.flowing, "mod:block/honey/flow");
  assert.equal(picturesOf("sludge")?.flowing, "mod:fluid/sludge");
  assert.equal(picturesOf("sign"), undefined);
  assert.equal(picturesOf("tank"), undefined);
});

test("a picture tells how much shows through it", () => {
  const opacities = (opacityAt: (x: number) => number) =>
    decode(pngOf(16, 16, (x) => [...ROCK, opacityAt(x)]));

  assert.equal(seeThrough(opacities(() => 255)), OPAQUE);
  assert.equal(seeThrough(opacities((x) => (x > 12 ? 0 : 255))), HOLES);
  assert.equal(seeThrough(opacities(() => 120)), CLEAR);
});

test("only a gray picture is meant to be colored in", () => {
  const colored = (color: number[]) => decode(pngOf(16, 16, () => color));

  assert.equal(isGray(colored(ROCK)), true);
  assert.equal(isGray(colored(FLECK)), false);
  assert.equal(isGray(colored([...FLECK, 0])), true);
});

test("a picture is colored in without losing its holes", () => {
  const [LEAF, HOLE] = [
    [200, 200, 200],
    [100, 100, 100, 0],
  ];
  const plant = decode(pngOf(2, 1, (x) => (x === 0 ? LEAF : HOLE)));
  const { data } = coloredIn(plant, [0.5, 1, 0]);

  assert.deepEqual([...data], [100, 200, 0, 255, 50, 100, 0, 0]);
});
