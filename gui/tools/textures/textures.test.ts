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
import { layersOf, modelOf } from "./models.ts";
import { Pack } from "./pack.ts";
import {
  decode,
  firstPicture,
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

test("a file with many pictures is drawn as its first", () => {
  const inFirst = (x: number, y: number) => x < 16 && y < 16;
  const colorAt = (x: number, y: number) => (inFirst(x, y) ? FLECK : ROCK);
  const frames = decode(pngOf(16, 48, colorAt));
  const joined = decode(pngOf(80, 16, colorAt));
  const fusion = { type: "connecting", layout: "pieced" };

  for (const picture of [
    firstPicture(frames, { animation: {} }),
    firstPicture(joined, { fusion }),
  ]) {
    assert.deepEqual([picture.width, picture.height], [16, 16]);
    assert.deepEqual(pixel(picture, 15, 15), FLECK);
  }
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
