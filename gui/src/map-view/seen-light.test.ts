import assert from "node:assert/strict";
import { test } from "node:test";
import { BlockShapes } from "../block-shapes.ts";
import { NO_PACK, type PackIndex } from "../pack-index.ts";
import { SeenWorld, type Sight } from "../seen-world.ts";
import { CLEAR, OPAQUE, plainBox, WHOLE_BLOCK } from "../shape.ts";
import { keyOf, type Position, SEA_LEVEL } from "../world.ts";
import { SeenLight } from "./seen-light.ts";

const whole = { variants: [{ state: "", choices: [{ model: 0 }] }] };
const PACK: PackIndex = {
  ...NO_PACK,
  blocks: {
    "minecraft:stone": [0, 0],
    "minecraft:glass": [0, 1],
    "minecraft:oak_leaves": [0, 1],
    "minecraft:lantern": [0, 2],
    "minecraft:stone_slab": [1, 3, 4],
  },
  rules: [
    whole,
    {
      variants: [
        { state: "type=bottom", choices: [{ model: 0 }] },
        { state: "type=top", choices: [{ model: 1 }] },
      ],
    },
  ],
  models: [
    [0, 0],
    [0, 1],
    [1, 0],
    [2, 0],
    [3, 0],
  ],
  shapes: [
    [plainBox(...WHOLE_BLOCK)],
    [plainBox([5, 0, 5], [11, 9, 11])],
    [plainBox([0, 0, 0], [16, 8, 16])],
    [plainBox([0, 8, 0], [16, 16, 16])],
  ],
  tiles: [
    [0, 0, 1, OPAQUE],
    [1, 0, 1, CLEAR],
  ],
  liquids: {
    "minecraft:water": { still: 1, flowing: 1, isTinted: true },
    "minecraft:lava": { still: 0, flowing: 0, isTinted: false },
  },
};

const of = (name: string, state = {}) => ({ name: `minecraft:${name}`, state });
const [STONE, GLASS, LEAVES] = [of("stone"), of("glass"), of("oak_leaves")];
const [LANTERN, WATER] = [of("lantern"), of("water")];
const [LOW_SLAB, HIGH_SLAB] = ["bottom", "top"].map((type) =>
  of("stone_slab", { type }),
) as [ReturnType<typeof of>, ReturnType<typeof of>];

const DEEP = -20;
const at = (x: number, y = DEEP, z = 0): Position => ({ x, y, z });

function world() {
  const seen = new SeenWorld();
  const light = new SeenLight(seen, new BlockShapes(PACK));
  const see = (position: Position, sight: NonNullable<Sight> | null) => {
    seen.see(position, sight);
    light.changed(position);
  };
  const lamps = (...places: Position[]) => {
    light.settle();
    return places.map((place) => light.at(place).lamps);
  };
  const sky = (...places: Position[]) => {
    light.settle();
    return places.map((place) => light.at(place).sky);
  };
  const water = (...places: Position[]) => {
    light.settle();
    return places.map((place) => light.at(place).water);
  };
  return { seen, light, see, lamps, sky, water };
}

const along = (from: number, to: number) =>
  Array.from({ length: to - from + 1 }, (_, i) => from + i);

/** A tunnel to the east from 0, one block wide, in rock that nobody has seen. */
function tunnel(length: number) {
  const map = world();
  for (const x of along(0, length - 1)) map.see(at(x), null);
  return map;
}

/** A pillar of open air down from the sky, in a world of solid rock. */
function shaft(bottom: number) {
  const map = world();
  for (const y of along(bottom, SEA_LEVEL - 1)) map.see(at(0, y), null);
  return map;
}

test("a lamp's light loses a level with every block, also around a corner", () => {
  const { see, lamps } = tunnel(20);
  see(at(0), LANTERN);
  see(at(3, DEEP, 1), null);
  assert.deepEqual(
    lamps(at(0), at(1), at(3), at(3, DEEP, 1)),
    [15, 14, 12, 11],
  );
  assert.deepEqual(lamps(at(14), at(15), at(16)), [1, 0, 0]);
});

test("a tunnel without a lamp is dark", () => {
  const { light } = tunnel(3);
  light.settle();
  assert.deepEqual(light.at(at(1)), { lamps: 0, sky: 0, water: 0 });
});

test("no light gets through a solid block or rock that nobody has seen", () => {
  const { see, lamps } = tunnel(5);
  see(at(0), LANTERN);
  see(at(2), STONE);
  see(at(1, DEEP, 2), null);
  assert.deepEqual(lamps(at(1), at(3), at(1, DEEP, 2)), [14, 0, 0]);
});

test("light goes through glass as if it were air", () => {
  const { see, lamps } = tunnel(5);
  see(at(0), LANTERN);
  see(at(1), GLASS);
  assert.deepEqual(lamps(at(1), at(2)), [14, 13]);
});

test("a slab stops light only on the side that it fills", () => {
  const [low, high] = [DEEP - 1, DEEP + 1];
  const { see, lamps } = tunnel(4);
  see(at(0), LANTERN);
  see(at(1), LOW_SLAB);
  see(at(1, low), null);
  see(at(1, high), null);
  // Through the open half of its side, and out at the top but not the bottom.
  assert.deepEqual(lamps(at(2), at(1, high), at(1, low)), [13, 13, 0]);
  see(at(1), HIGH_SLAB);
  assert.deepEqual(lamps(at(2), at(1, high), at(1, low)), [13, 0, 13]);
});

test("a low slab and a high one beside each other stop light together", () => {
  const { see, lamps } = tunnel(4);
  see(at(0), LANTERN);
  see(at(1), LOW_SLAB);
  see(at(2), HIGH_SLAB);
  assert.deepEqual(lamps(at(1), at(2), at(3)), [14, 0, 0]);
});

test("daylight falls straight down as bright as it is, and then sideways", () => {
  const { see, sky } = shaft(10);
  for (const x of along(1, 16)) see(at(x, 10), null);
  assert.deepEqual(sky(at(0, 62), at(0, 10)), [15, 15]);
  assert.deepEqual(sky(at(1, 10), at(5, 10), at(15, 10)), [14, 10, 0]);
});

test("water and leaves take a level of daylight with every block", () => {
  for (const block of [WATER, LEAVES]) {
    const { see, sky } = shaft(50);
    for (const y of [60, 61, 62]) see(at(0, y), block);
    const depths = [at(0, 62), at(0, 61), at(0, 60), at(0, 59), at(0, 58)];
    assert.deepEqual(sky(...depths), [14, 13, 12, 11, 10], block.name);
  }
});

test("a place knows how much water stands over it", () => {
  const { see, water } = shaft(50);
  for (const y of [60, 61, 62]) see(at(0, y), WATER);
  const depths = [at(0, 63), at(0, 62), at(0, 61), at(0, 59), at(0, 58)];
  assert.deepEqual(water(...depths), [0, 0, 1, 3, 0]);
  see(at(0, 61), null);
  assert.deepEqual(water(...depths), [0, 0, 1, 1, 0]);
});

test("a place that's seen later, far down, knows it too", () => {
  const { see, water } = shaft(48);
  for (const y of along(48, SEA_LEVEL - 1)) see(at(0, y), WATER);
  const deeper = [at(0, 47), at(0, 46)];
  assert.deepEqual(water(at(0, 48)), [SEA_LEVEL - 1 - 48]);
  for (const place of deeper) see(place, WATER);
  assert.deepEqual(water(...deeper), [SEA_LEVEL - 48, SEA_LEVEL - 47]);
});

test("what nobody has seen over the sea is open sky", () => {
  const { see, sky } = world();
  see(at(0, 80), null);
  assert.deepEqual(sky(at(0, 80), at(0, 79), at(0, SEA_LEVEL)), [15, 15, 15]);
  assert.deepEqual(sky(at(0, SEA_LEVEL - 1), at(500, 90, 500)), [14, 15]);
});

test("what nobody has seen under a solid block is rock, until that's gone", () => {
  const { see, sky } = world();
  const room = at(0, 70);
  see(room, null);
  for (const x of [-1, 0, 1])
    for (const z of [-1, 0, 1]) see(at(x, 75, z), STONE);
  assert.deepEqual(sky(room), [0]);
  see(at(0, 75), null);
  assert.deepEqual(sky(room), [15]);
  see(at(0, 74), STONE);
  assert.deepEqual(sky(room), [0]);
});

test("light goes away with its lamp, and comes back through a wall dug out", () => {
  const { see, lamps } = tunnel(20);
  see(at(0), LANTERN);
  see(at(17), LANTERN);
  assert.deepEqual(lamps(at(2), at(9)), [13, 7]);
  see(at(17), null);
  assert.deepEqual(lamps(at(2), at(9), at(17)), [13, 6, 0]);
  see(at(5), STONE);
  assert.deepEqual(lamps(at(4), at(9)), [11, 0]);
  see(at(5), null);
  assert.deepEqual(lamps(at(5), at(9)), [10, 6]);
});

test("a solid block is as bright as what would come in from around it", () => {
  const { see, light, lamps } = tunnel(4);
  see(at(0), LANTERN);
  see(at(2), STONE);
  assert.deepEqual(lamps(at(2)), [13]);
  assert.ok(light.around(at(2)).packedAt(at(2)) < 0);
});

test("a change tells every section where the light is another", () => {
  const { see, light } = tunnel(40);
  see(at(100), null);
  light.settle();
  see(at(12), LANTERN);
  const regions = light.settle();
  const starts = regions.map(({ low }) => low.x).toSorted((a, b) => a - b);
  const ends = regions.map(({ high }) => high.x).toSorted((a, b) => a - b);
  assert.deepEqual(
    [starts, ends],
    [
      [0, 16],
      [15, 26],
    ],
  );
  see(at(39), STONE);
  assert.deepEqual(light.settle(), []);
});

test("light that changes block by block is as if it had all been seen at once", () => {
  const { seen, light, see } = world();
  const kinds = [null, null, null, STONE, STONE, WATER, LEAVES, GLASS];
  const all = [...kinds, LOW_SLAB, HIGH_SLAB, LANTERN];
  let seed = 7;
  const pick = (count: number) => {
    seed = (seed * 48271) % 2147483647; // as good as random
    return seed % count;
  };
  const places = new Map<string, Position>();
  // Across the corner of eight sections, from under the sea to over it.
  const change = () => {
    const place = at(11 + pick(10), 56 + pick(18), 11 + pick(10));
    places.set(keyOf(place), place);
    see(place, all[pick(all.length)] ?? null);
  };
  for (let i = 0; i < 1200; i++) change();
  light.settle();

  for (let round = 0; round < 60; round++) {
    for (let i = 0; i <= pick(6); i++) change();
    light.settle();
    const anew = new SeenLight(seen, new BlockShapes(PACK));
    for (const place of places.values()) anew.changed(place);
    anew.settle();
    for (let x = 4; x < 28; x++)
      for (let y = 50; y < 82; y++)
        for (let z = 4; z < 28; z++) {
          const place = at(x, y, z);
          const [now, then] = [light.at(place), anew.at(place)];
          if (now.lamps === then.lamps && now.sky === then.sky)
            if (now.water === then.water) continue;
          assert.deepEqual(now, then, `${keyOf(place)} in round ${round}`);
        }
  }
});
