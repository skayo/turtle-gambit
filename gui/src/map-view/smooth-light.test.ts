import assert from "node:assert/strict";
import { test } from "node:test";
import { BlockShapes } from "../block-shapes.ts";
import { NO_PACK, type PackIndex } from "../pack-index.ts";
import { SeenWorld, type Sight } from "../seen-world.ts";
import { OPAQUE, plainBox, WHOLE_BLOCK } from "../shape.ts";
import { type Position, SIDES } from "../world.ts";
import { FaceBuilder } from "./faces.ts";
import { SeenLight } from "./seen-light.ts";

const PACK: PackIndex = {
  ...NO_PACK,
  blocks: {
    "minecraft:stone": [0, 0],
    "minecraft:glowstone": [0, 0],
    "minecraft:lantern": [0, 1],
    carpet: [0, 2],
  },
  rules: [{ variants: [{ state: "", choices: [{ model: 0 }] }] }],
  models: [
    [0, 0],
    [1, 0],
    [2, 0],
  ],
  shapes: [
    [plainBox(...WHOLE_BLOCK)],
    [plainBox([5, 0, 5], [11, 9, 11])],
    [plainBox([0, 0, 0], [8, 1, 16])],
  ],
  tiles: [[0, 0, 1, OPAQUE]],
};
const HERE: Position = { x: 0, y: 0, z: 0 };
const of = (name: string) => ({ name, state: {} });
const STONE = of("minecraft:stone");
const [LANTERN, GLOWSTONE] = [
  of("minecraft:lantern"),
  of("minecraft:glowstone"),
];
const FLOOR = -21;
const at = (x: number, z: number, y = FLOOR + 1): Position => ({ x, y, z });

type Corner = { place: string; light: number[]; color: number[] };

/** A room one block high with a stone floor, with some things standing in it. */
function room(width: number, things: [Position, NonNullable<Sight>][]) {
  const seen = new SeenWorld();
  const shapes = new BlockShapes(PACK);
  const light = new SeenLight(seen, shapes);
  const see = (position: Position, sight: NonNullable<Sight> | null) => {
    seen.see(position, sight);
    light.changed(position);
  };
  for (let x = 0; x < width; x++)
    for (let z = 0; z < 3; z++) {
      see(at(x, z), null);
      see(at(x, z, FLOOR), STONE);
    }
  for (const [position, sight] of things) see(position, sight);
  light.settle();

  /** The corners of the faces of a block that show, four for each face. */
  return (cell: Position): Corner[] => {
    const builder = new FaceBuilder(seen, shapes, light.around(cell));
    const quads = builder.facesAt(cell);
    const mesh = builder.meshOf(
      quads.map((quad) => [quad, cell] as const),
      HERE,
    );
    const threes = (list: number[], i: number) => list.slice(i * 3, i * 3 + 3);
    return Array.from({ length: quads.length * 4 }, (_, i) => ({
      place: threes(mesh.position, i).join(),
      light: threes(mesh.light, i),
      color: threes(mesh.color, i),
    }));
  };
}

test("without any light to go by, all is in full daylight", () => {
  const seen = new SeenWorld();
  seen.see(HERE, STONE);
  for (const side of SIDES) seen.see(side, null);
  const { light } = new FaceBuilder(seen, new BlockShapes(PACK)).facesOf(
    [HERE],
    HERE,
  );
  assert.equal(light.length, 6 * 4 * 3);
  for (let i = 0; i < light.length; i += 3) {
    assert.deepEqual(light.slice(i, i + 3), [0, 1, 0]);
  }
});

test("a corner is as bright as the four places that meet there on average", () => {
  const corners = room(6, [[at(0, 1), LANTERN]])(at(2, 1, FLOOR));
  // Its own place has 13, those beside it 14, 12, 12, and 12, and so on.
  const lamps = corners.map(({ place, light: [lamps = 0] }) => [
    place,
    Math.round(lamps * 15 * 4),
  ]);
  assert.deepEqual(Object.fromEntries(lamps), {
    "1.5,-20.5,0.5": 13 + 14 + 12 + 13,
    "2.5,-20.5,0.5": 13 + 12 + 12 + 11,
    "1.5,-20.5,1.5": 13 + 14 + 12 + 13,
    "2.5,-20.5,1.5": 13 + 12 + 12 + 11,
  });
});

test("rock around a corner counts as much as the darkest place beside it", () => {
  const corners = room(6, [[at(0, 1), LANTERN]])(at(2, 0, FLOOR));
  const wall = corners.filter(({ place }) => place.endsWith(",-0.5"));
  const lamps = wall.map(({ light: [lamps = 0] }) => Math.round(lamps * 60));
  // At one end of the wall there are 12 and 13, and at the other 12 and 11.
  assert.deepEqual(lamps.toSorted(), [12 + 11 + 11 + 11, 12 + 13 + 12 + 12]);
});

test("a corner between two blocks gets no light from behind them", () => {
  const corners = room(6, [
    [at(0, 1), LANTERN],
    [at(4, 0), LANTERN],
    [at(3, 0), STONE],
    [at(4, 1), STONE],
  ])(at(3, 1, FLOOR));
  const hidden = corners.find(({ place }) => place === "3.5,-20.5,0.5");
  assert.equal(hidden?.light[0], 12 / 15);
});

test("the light has no seam where two faces meet, also between sections", () => {
  const facesOf = room(34, [
    [at(14, 1), LANTERN],
    [at(27, 0), GLOWSTONE],
  ]);
  const lightAt = new Map<string, number[]>();
  let met = 0;
  for (let x = 0; x < 26; x++)
    for (let z = 0; z < 3; z++)
      for (const { place, light } of facesOf(at(x, z, FLOOR))) {
        const other = lightAt.get(place);
        if (other) assert.deepEqual(light, other, place);
        if (other) met++;
        lightAt.set(place, light);
      }
  assert.ok(met > 100);
});

test("a face that covers half a side takes its light from between the corners", () => {
  const facesOf = room(6, [
    [at(0, 1), LANTERN],
    [at(3, 1), of("carpet")],
  ]);
  const top = facesOf(at(3, 1)).filter(({ place }) => {
    const [, y] = place.split(",");
    return Number(y) > FLOOR + 0.52;
  });
  const lampsAt = (x: number) =>
    top.find(({ place }) => place.startsWith(`${x},`))?.light[0] ?? 0;
  const near = (12 + 13 + 11 + 12) / 60;
  const far = (12 + 11 + 11 + 10) / 60;
  assert.ok(Math.abs(lampsAt(2.5) - near) < 1e-9);
  assert.ok(Math.abs(lampsAt(3) - (near + far) / 2) < 1e-9);
});

test("what glows is at its brightest all over, without dark corners", () => {
  const facesOf = room(6, [
    [at(2, 1, FLOOR), GLOWSTONE],
    [at(2, 2), STONE],
  ]);
  const [lamp, floor] = [2, 3].map((x) => facesOf(at(x, 1, FLOOR))) as [
    Corner[],
    Corner[],
  ];
  for (const { light } of lamp) assert.equal(light[0], 1);
  for (let i = 0; i < lamp.length; i += 4) {
    const colors = lamp.slice(i, i + 4).map(({ color }) => color.join());
    assert.equal(new Set(colors).size, 1);
  }
  assert.ok(floor.every(({ light: [lamps = 0] }) => lamps < 1));
  assert.ok(new Set(floor.map(({ color }) => color.join())).size > 1);
});

test("a corner under water knows how deep it is", () => {
  const seen = new SeenWorld();
  const shapes = new BlockShapes({
    ...PACK,
    liquids: { "minecraft:water": { still: 0, flowing: 0, isTinted: true } },
  });
  const light = new SeenLight(seen, shapes);
  const see = (position: Position, name: string) => {
    seen.see(position, of(name));
    light.changed(position);
  };
  for (let x = -1; x <= 1; x++)
    for (let z = -1; z <= 1; z++) {
      see(at(x, z, 58), "minecraft:stone");
      for (const y of [59, 60, 61, 62]) see(at(x, z, y), "minecraft:water");
    }
  see(at(1, 0, 59), "minecraft:stone");
  light.settle();
  const cell = at(0, 0, 58);
  const builder = new FaceBuilder(seen, shapes, light.around(cell));
  const { light: list } = builder.facesOf([cell], HERE);
  const corners = [0, 3, 6, 9].map((i) => list.slice(i, i + 3));
  for (const corner of corners) assert.deepEqual(corner, [0, 11 / 15, 3]);
});
