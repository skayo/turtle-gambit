import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";
import { zipSync } from "fflate";
import { PNG } from "pngjs";
import {
  CLEAR,
  HOLES,
  OPAQUE,
  plainBox,
  quadsOf,
  WHITE,
  WHOLE_BLOCK,
} from "../../src/shape.ts";
import { rulesOf } from "./blockstates.ts";
import { BLOCKS } from "./drawn-in-code.ts";
import { layersOf, liquidOf, modelOf } from "./models.ts";
import { Pack } from "./pack.ts";
import {
  decode,
  framesOf,
  isGray,
  type Picture,
  seeThrough,
  toTile,
} from "./tile.ts";

const ROCK = [80, 80, 85];
const FLECK = [60, 220, 210];

const folder = mkdtempSync(join(tmpdir(), "textures-"));
after(() => rmSync(folder, { recursive: true }));
let jars = 0;

function packOf(files: Record<string, unknown>, textures: string[]): Pack {
  const zipped: Record<string, Uint8Array> = {};
  for (const [path, json] of Object.entries(files)) {
    zipped[`${path}.json`] = new TextEncoder().encode(JSON.stringify(json));
  }
  for (const texture of textures) {
    zipped[`assets/mod/textures/${texture}.png`] = pngOf(16, 16, () => ROCK);
  }
  const jar = join(folder, `${++jars}.jar`);
  writeFileSync(jar, zipSync(zipped));
  return new Pack([jar]);
}

function pngOf(
  width: number,
  height: number,
  colorAt: (x: number, y: number) => number[],
): Buffer {
  const png = new PNG({ width, height });
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const [r = 0, g = 0, b = 0, opacity = 255] = colorAt(x, y);
      png.data.set([r, g, b, opacity], (y * width + x) * 4);
    }
  }
  return PNG.sync.write(png);
}

function pixel({ width, data }: Picture, x: number, y: number): number[] {
  return [...data.subarray((y * width + x) * 4, (y * width + x) * 4 + 3)];
}

const model = (name: string) => `assets/mod/models/block/${name}`;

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
  const pack = packOf({}, []);
  const { rules, models } = rulesOf(BLOCKS["minecraft:chest"]);
  assert.ok("variants" in rules);
  for (const facing of ["north", "east", "south", "west"]) {
    const { choices } =
      rules.variants.find(
        ({ state }) => state === `type=single,facing=${facing}`,
      ) ?? assert.fail();
    const [choice] = choices;
    const { boxes } = modelOf(pack, models[choice?.model ?? -1] ?? "");
    const [, , latch] = boxes;
    const front = quadsOf(latch ? [latch] : [], [WHITE], choice);
    const ends = front.flatMap(({ corners }) => corners);
    const at = { north: 2, south: 2, east: 0, west: 0 }[facing] ?? 0;
    const isHighEnd = facing === "south" || facing === "east";
    const middle =
      ends.reduce((sum, end) => sum + (end[at] ?? 0), 0) / ends.length;

    assert.equal(middle > 0.5, isHighEnd);
    assert.ok(Math.abs(middle - 0.5) > 0.4);
  }
});

test("an Ender Storage chest has the shape of a chest and its own picture", () => {
  const pack = packOf({}, []);
  const shapeOf = (block: string) => {
    const { models } = rulesOf(BLOCKS[block]);
    return modelOf(pack, models[0] ?? "");
  };
  const { boxes, textures } = shapeOf("enderstorage:ender_chest");

  assert.deepEqual(boxes, shapeOf("minecraft:ender_chest").boxes);
  assert.deepEqual(textures, ["enderstorage:enderchest"]);
});

test("a disk drive turns with its state, and is the mod's own model", () => {
  const { models } = rulesOf(BLOCKS["refinedstorage:disk_drive"]);

  assert.deepEqual(
    [...new Set(models)],
    ["refinedstorage:block/disk_drive/base"],
  );
});

test("a gold barrel is an oak one with gold around it", () => {
  const { models } = rulesOf(BLOCKS["sophisticatedstorage:gold_barrel"]);
  const { boxes, textures } = modelOf(packOf({}, []), models[0] ?? "");
  const pictureOf = (box: number, side: string) =>
    textures[boxes[box]?.faces.find(([name]) => name === side)?.[1] ?? -1];

  assert.equal(pictureOf(0, "up"), "sophisticatedstorage:block/oak_barrel_top");
  assert.equal(
    pictureOf(1, "up"),
    "sophisticatedstorage:block/gold_barrel_top",
  );
  assert.equal(
    pictureOf(1, "north"),
    "sophisticatedstorage:block/gold_barrel_side",
  );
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
