import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";
import { zipSync } from "fflate";
import { PNG } from "pngjs";
import { facesOf, layersOf, quadsOf } from "./models.ts";
import { Pack } from "./pack.ts";
import { decode, type Picture, shrinkingOre, toTile } from "./tile.ts";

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
      png.data.set([...colorAt(x, y), 255], (y * width + x) * 4);
    }
  }
  return PNG.sync.write(png);
}

function pixel({ width, data }: Picture, x: number, y: number): number[] {
  return [...data.subarray((y * width + x) * 4, (y * width + x) * 4 + 3)];
}

const face = (texture: string) => ({ texture, isTinted: false });

test("a block's faces come from its model and that model's parents", () => {
  const pack = packOf(
    {
      "assets/mod/blockstates/oven": {
        variants: { "facing=north": [{ model: "mod:block/oven", y: 90 }] },
      },
      "assets/mod/models/block/oven": {
        parent: "mod:block/box",
        textures: { lid: "mod:block/lid", front: "mod:block/door" },
      },
      "assets/mod/models/block/box": {
        textures: { front: "mod:block/missing" },
        elements: [
          { from: [6, 16, 6], to: [8, 20, 8], faces: {} },
          {
            from: [0, 0, 0],
            to: [16, 16, 16],
            faces: {
              up: { texture: "#lid" },
              north: { texture: "#front" },
            },
          },
        ],
      },
    },
    ["block/lid", "block/door"],
  );

  assert.deepEqual(facesOf(pack, "mod:oven"), {
    top: face("mod:block/lid"),
    side: face("mod:block/door"),
    bottom: face("mod:block/lid"),
  });
});

test("a face shows its piece of the picture, turned as the model says", () => {
  const side = (rotation?: number) => ({
    "assets/mod/models/block/peg": {
      textures: { wood: "mod:block/wood" },
      elements: [
        {
          from: [4, 0, 4],
          to: [12, 8, 12],
          faces: { north: { texture: "#wood", rotation }, up: undefined },
        },
      ],
    },
  });
  const uvOf = (rotation?: number) => {
    const pack = packOf(side(rotation), ["block/wood"]);
    const [quad, ...others] = quadsOf(pack, "mod:block/peg");
    assert.deepEqual(others, []);
    return quad?.uv;
  };

  const upright = [
    [0.25, 0.5],
    [0.25, 1],
    [0.75, 1],
    [0.75, 0.5],
  ];
  assert.deepEqual(uvOf(), upright);
  assert.deepEqual(uvOf(90), [...upright.slice(1), upright[0]]);
});

test("a block with no shape of its own uses the picture it breaks into", () => {
  const pack = packOf(
    {
      "assets/mod/blockstates/goo": { variants: { "": { model: "mod:goo" } } },
      "assets/mod/models/goo": { textures: { particle: "mod:block/goo" } },
    },
    ["block/goo"],
  );

  assert.deepEqual(facesOf(pack, "mod:goo")?.side, face("mod:block/goo"));
});

test("a block whose pictures are missing has no faces", () => {
  const pack = packOf(
    { "assets/mod/blockstates/lost": { variants: { "": { model: "gone" } } } },
    [],
  );

  assert.equal(facesOf(pack, "mod:lost"), undefined);
});

test("an item is the layers of its icon", () => {
  const layers = { layer0: "mod:item/flask", layer1: "mod:item/liquid" };
  const pack = packOf(
    { "assets/mod/models/item/potion": { textures: layers } },
    ["item/flask", "item/liquid"],
  );

  assert.deepEqual(layersOf(pack, "mod:potion"), Object.values(layers));
});

test("a tag holds the blocks of the tags inside it, even in a circle", () => {
  const pack = packOf(
    {
      "data/c/tags/block/ores": {
        values: ["#c:ores/tin", { id: "mod:lead_ore", required: false }],
      },
      "data/c/tags/block/ores/tin": { values: ["mod:tin_ore", "#c:ores"] },
    },
    [],
  );

  assert.deepEqual([...pack.blocksTagged("c:ores")].toSorted(), [
    "mod:lead_ore",
    "mod:tin_ore",
  ]);
});

test("a picture with stray bytes after its end still reads", () => {
  const png = Buffer.concat([pngOf(16, 16, () => ROCK), Buffer.from("junk")]);

  assert.deepEqual(pixel(decode(png), 5, 5), ROCK);
});

test("a tile is as sharp as its picture, up to the widest", () => {
  const widthOf = (size: number, widest?: number) =>
    toTile(decode(pngOf(size, size, () => ROCK)), widest).width;

  assert.deepEqual(
    [8, 16, 32, 48, 64, 256].map((size) => widthOf(size)),
    [16, 16, 32, 32, 64, 64],
  );
  assert.equal(widthOf(64, 16), 16);
});

test("an animation's tile is its first frame", () => {
  const frames = pngOf(16, 48, (_, y) => (y < 16 ? FLECK : ROCK));

  assert.deepEqual(pixel(toTile(decode(frames)), 8, 15), FLECK);
});

test("an ore's rock goes pale, and its flecks win from far away", () => {
  const isFleck = (x: number, y: number) => x > 5 && x < 9 && y > 5 && y < 9;
  const ore = decode(pngOf(16, 16, (x, y) => (isFleck(x, y) ? FLECK : ROCK)));
  const [near, , , , far] = shrinkingOre(ore) as [Picture, ...Picture[]];

  assert.deepEqual(pixel(near, 7, 7), FLECK);
  assert.ok((pixel(near, 0, 0)[0] ?? 0) > 130);
  assert.deepEqual(pixel(far as Picture, 0, 0), FLECK);
});
