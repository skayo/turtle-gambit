import assert from "node:assert/strict";
import { test } from "node:test";
import { BlockShapes } from "../block-shapes.ts";
import { NO_PACK, type PackIndex } from "../pack-index.ts";
import { SeenWorld, type Sight } from "../seen-world.ts";
import { CLEAR, OPAQUE, plainBox, WHOLE_BLOCK } from "../shape.ts";
import { DOWN, type Position, plus, SEA_LEVEL, SIDES, UP } from "../world.ts";
import { FaceBuilder } from "./faces.ts";
import { SeenLight } from "./seen-light.ts";

const HERE: Position = { x: 0, y: 0, z: 0 };
const block = (name: string) => ({ name, state: {} });
const [STONE, GLASS, TORCH] = [block("stone"), block("glass"), block("torch")];
const LAMP = block("lamp");
const WATER = block("minecraft:water");
const WET_SLAB = { name: "slab", state: { waterlogged: true } };

const one = { variants: [{ state: "", choices: [{ model: 0 }] }] };
const PACK: PackIndex = {
  ...NO_PACK,
  blocks: {
    stone: [0, 0],
    glass: [0, 1],
    torch: [0, 2],
    lamp: [0, 3],
    slab: [0, 4],
    cable: [1, 2, 5],
    window: [0, 6],
  },
  joining: { cable: { network: "cable", hasArms: true } },
  rules: [
    one,
    {
      parts: [
        { choices: [{ model: 0 }] },
        { when: { joined_up: true }, choices: [{ model: 1, x: 3 }] },
      ],
    },
  ],
  models: [
    [0, 0],
    [0, 1],
    [1, 0],
    [0, 2],
    [2, 0],
    [3, 0],
    [0, [1, 0, 0]],
  ],
  seamless: [[1, 2, 2, 2, 2]],
  joins: ["same state"],
  shapes: [
    [plainBox(...WHOLE_BLOCK)],
    [plainBox([7, 0, 7], [9, 10, 9])],
    [plainBox([0, 0, 0], [16, 8, 16])],
    [plainBox([7, 7, 0], [9, 9, 7])],
  ],
  tiles: [
    [0, 0, 1, OPAQUE],
    [1, 0, 1, CLEAR],
    [2, 0, 1, OPAQUE, 7],
  ],
  liquids: { "minecraft:water": { still: 1, flowing: 1, isTinted: true } },
};

type Place = [Position, NonNullable<Sight> | null];

function worldOf(cells: Place[]): SeenWorld {
  const seen = new SeenWorld();
  for (const [position, sight] of cells) seen.see(position, sight);
  return seen;
}

/** The faces of a cell, with the dark walls around it apart. */
function facesIn(seen: SeenWorld, cell: Position) {
  const builder = new FaceBuilder(seen, new BlockShapes(PACK));
  const { triangles, ...mesh } = builder.facesOf([cell], HERE);
  const { solid, clear } = triangles;
  const ownEnd = solid.length - 6 * builder.unseenWallsOf(cell).length;
  return {
    ...mesh,
    clear,
    solid: solid.slice(0, ownEnd),
    unseen: solid.slice(ownEnd),
  };
}

/** How many faces a list of triangles draws. */
const count = (triangles: number[]) => triangles.length / 6;

function brightnessOf(seen: SeenWorld, cell: Position): number[] {
  const { color, solid } = facesIn(seen, cell);
  assert.equal(count(solid), 1);
  return [0, 1, 2, 3].map((corner) => Number(color[corner * 3]?.toFixed(2)));
}

/** A floor of rock with open space over it, as wide as given. */
function floor(width: number): SeenWorld {
  const cells: Place[] = [];
  for (let x = -5; x <= 5; x++) {
    for (let z = -width; z <= width; z++) {
      cells.push([{ x, y: 0, z }, null], [{ x, y: -1, z }, STONE]);
    }
  }
  return worldOf(cells);
}

test("a block shows only the sides that face open space", () => {
  const seen = worldOf([
    [HERE, STONE],
    [UP, null],
    [DOWN, STONE],
  ]);
  const { solid, unseen } = facesIn(seen, HERE);

  assert.equal(count(solid), 1);
  assert.equal(count(unseen), 0);
});

test("a cable shows its arm toward the next one, on the map and when pointed at", () => {
  const CABLE = block("cable");
  const alone = worldOf([
    [HERE, CABLE],
    [UP, null],
  ]);
  const joined = worldOf([
    [HERE, CABLE],
    [UP, CABLE],
  ]);
  const shownIn = (seen: SeenWorld) => count(facesIn(seen, HERE).solid);
  const wholeIn = (seen: SeenWorld) =>
    new FaceBuilder(seen, new BlockShapes(PACK)).wholeAt(HERE).length;

  // The next cable hides the end of the arm.
  assert.equal(shownIn(joined) - shownIn(alone), 5);
  assert.equal(wholeIn(joined) - wholeIn(alone), 6);
});

test("a block shows through glass, and glass only where nothing hides it", () => {
  const seen = worldOf([
    [HERE, STONE],
    [UP, GLASS],
    [plus(UP, UP), GLASS],
  ]);

  assert.equal(count(facesIn(seen, HERE).solid), 1);
  assert.equal(count(facesIn(seen, UP).clear), 0);

  seen.see(plus(UP, UP), null);
  assert.equal(count(facesIn(seen, UP).clear), 1);
});

test("a block smaller than its space shows whole and hides nothing", () => {
  const seen = worldOf([
    [HERE, TORCH],
    [DOWN, STONE],
  ]);
  const torch = facesIn(seen, HERE);

  assert.equal(count(torch.solid), 5);
  assert.equal(count(torch.unseen), 5);
  assert.equal(count(facesIn(seen, DOWN).solid), 1);
});

test("open space has a wall wherever no turtle has looked", () => {
  const seen = worldOf([
    [HERE, null],
    [UP, null],
    [DOWN, STONE],
  ]);
  const { solid, unseen } = facesIn(seen, HERE);

  assert.equal(count(solid), 0);
  assert.equal(count(unseen), 4);
});

test("outdoors, open air goes on where no turtle has looked", () => {
  const wallsAt = (y: number, over: Sight) => {
    const here = { ...HERE, y };
    const seen = worldOf([[here, null]]);
    if (over !== undefined) seen.see(plus(here, UP), over);
    return count(facesIn(seen, here).unseen);
  };

  assert.equal(wallsAt(SEA_LEVEL, undefined), 0);
  assert.equal(wallsAt(SEA_LEVEL, null), 0);
  assert.equal(wallsAt(SEA_LEVEL, TORCH), 0);
  assert.equal(wallsAt(SEA_LEVEL, STONE), 5, "in a tunnel through a hill");
  assert.equal(wallsAt(SEA_LEVEL - 1, undefined), 6);
});

test("a block outdoors shows every side, and one in rock only the open ones", () => {
  const sidesUnder = (y: number) => {
    const open = { ...HERE, y };
    const under = plus(open, DOWN);
    const seen = worldOf([
      [open, null],
      [under, STONE],
    ]);
    return count(facesIn(seen, under).solid);
  };

  assert.equal(sidesUnder(SEA_LEVEL), 6);
  assert.equal(sidesUnder(SEA_LEVEL - 1), 1);
});

test("the rock over a tunnel through a hill doesn't hide what's in it", () => {
  const tunnel = { ...HERE, y: 80 };
  const ceiling = plus(tunnel, UP);
  const seen = worldOf([
    [tunnel, null],
    [ceiling, STONE],
  ]);

  assert.equal(count(facesIn(seen, ceiling).solid), 1);
});

test("a block outdoors is bright on the sides where no turtle has looked", () => {
  const open = { ...HERE, y: SEA_LEVEL };
  const under = plus(open, DOWN);
  const seen = worldOf([
    [open, null],
    [under, STONE],
  ]);

  const { color } = facesIn(seen, under);

  const north = color.slice(2 * 4 * 3, 3 * 4 * 3);
  assert.deepEqual(new Set(north), new Set([0.8]));
});

test("where no turtle has looked darkens a tunnel's floor, and not the ground", () => {
  const brightUnder = (y: number) => {
    const open = { ...HERE, y };
    const floor = plus(open, DOWN);
    const seen = worldOf(SIDES.map((side) => [plus(floor, side), STONE]));
    seen.see(floor, STONE);
    seen.see(open, null);
    return brightnessOf(seen, floor);
  };

  assert.deepEqual(brightUnder(SEA_LEVEL), [1, 1, 1, 1]);
  assert.deepEqual(brightUnder(SEA_LEVEL - 1), [0.4, 0.4, 0.4, 0.4]);
});

test("a block's face turns toward the open space it borders", () => {
  for (const side of SIDES) {
    const seen = worldOf([
      [HERE, STONE],
      [side, null],
    ]);
    const { position, solid } = facesIn(seen, HERE);

    assert.deepEqual(facingOf(solid, position), plus(side, HERE));
  }
});

test("a wall nobody has looked at turns toward the open space it borders", () => {
  for (const side of SIDES) {
    const others = SIDES.filter((other) => other !== side);
    const seen = worldOf([
      [HERE, null],
      ...others.map((other): Place => [other, STONE]),
    ]);
    const { position, unseen } = facesIn(seen, HERE);

    assert.equal(count(unseen), 1);
    assert.deepEqual(facingOf(unseen, position), plus(minus(HERE, side), HERE));
  }
});

test("a pool shows its surface and what's under it, and no sides", () => {
  const beside = { x: 1, y: 0, z: 0 };
  const seen = worldOf([
    [HERE, WATER],
    [beside, WATER],
    [UP, null],
    [DOWN, STONE],
  ]);

  // The surface shows from below too.
  assert.equal(count(facesIn(seen, HERE).clear), 2);
  assert.equal(count(facesIn(seen, DOWN).solid), 1);
});

/** The height and the color at the corners of the walls around some water. */
function wallsOf(cells: Place[]) {
  const { unseen, position, color } = facesIn(worldOf(cells), HERE);
  const corners = [...new Set(unseen)];
  return {
    heights: new Set(corners.map((i) => position[i * 3 + 1])),
    isBlue: corners.every(
      (i) => (color[i * 3 + 2] ?? 0) > 4 * (color[i * 3] ?? 0),
    ),
  };
}

test("where the sea goes on unseen it's blue, from its floor up to its surface", () => {
  const surface = -0.5 + 8 / 9;
  const atSurface = wallsOf([
    [HERE, WATER],
    [UP, null],
  ]);
  assert.deepEqual(atSurface, {
    heights: new Set([-0.5, surface]),
    isBlue: true,
  });
  const deeper = wallsOf([
    [HERE, WATER],
    [UP, WATER],
  ]);
  assert.deepEqual(deeper, { heights: new Set([-0.5, 0.5]), isBlue: true });
  assert.equal(wallsOf([[HERE, null]]).isBlue, false);
});

test("the open sea hides what a turtle has seen of it from the side", () => {
  const endsOf = (top: number, over: Sight) => {
    const water = [0, 1, 2].map((deep) => ({ x: 0, y: top - deep, z: 0 }));
    const seen = worldOf(water.map((cell) => [cell, WATER]));
    seen.see({ x: 0, y: top + 1, z: 0 }, over ?? null);
    const shapes = new BlockShapes(PACK);
    const light = new SeenLight(seen, shapes);
    for (const cell of water) light.changed(cell);
    light.settle();
    return water.map((cell) => {
      const builder = new FaceBuilder(seen, shapes, light.around(cell));
      const { triangles, position } = builder.facesOf([cell], cell);
      const { seaEnd } = triangles;
      for (let i = 0; i < seaEnd.length; i += 6) {
        const { x, y, z } = facingOf(seaEnd.slice(i, i + 6), position);
        const first = (seaEnd[i] ?? 0) * 3;
        const [a = 0, b = 0, c = 0] = position.slice(first, first + 3);
        assert.ok(a * x + b * y + c * z > 0, "it faces out of the water");
      }
      return count(seaEnd);
    });
  };
  const surface = SEA_LEVEL - 1;
  assert.deepEqual(endsOf(surface, null), [4, 4, 5]); // the lowest from below too
  assert.deepEqual(endsOf(surface - 20, STONE), [0, 0, 0]);
});

test("water isn't darker beside where no turtle has looked, but is beside rock", () => {
  const colorsWith = (beside: Place[]) => {
    const seen = worldOf([[HERE, WATER], [UP, null], ...beside]);
    const { color, position, clear } = facesIn(seen, HERE);
    const top = [...new Set(clear)].filter(
      (i) => (position[i * 3 + 1] ?? 0) > 0,
    );
    return new Set(top.map((i) => color[i * 3 + 2]));
  };
  assert.equal(colorsWith([]).size, 1);
  assert.equal(colorsWith([[{ x: 1, y: 0, z: 0 }, STONE]]).size, 2);
});

test("water leans toward open space, and not toward where no turtle looked", () => {
  const isLevel = (beside: Sight) => {
    const cells: Place[] = [
      [HERE, WATER],
      [UP, null],
    ];
    if (beside !== undefined) cells.push([{ x: 1, y: 0, z: 0 }, beside]);
    const { position, clear } = facesIn(worldOf(cells), HERE);
    const top = clear.slice(0, 6).map((corner) => position[corner * 3 + 1]);
    return new Set(top).size === 1;
  };

  assert.equal(isLevel(undefined), true);
  assert.equal(isLevel(STONE), true);
  assert.equal(isLevel(null), false);
});

test("a block that stands in water shows with the water around it", () => {
  const sides = SIDES.map((side): Place => [side, null]);
  const { solid, clear } = facesIn(worldOf([[HERE, WET_SLAB], ...sides]), HERE);

  assert.equal(count(solid), 6);
  // The slab covers the water's bottom, and the other 5 faces show both ways.
  assert.equal(count(clear), 10);
});

test("a mesh knows which of its pictures move", () => {
  const shapes = new BlockShapes(PACK);
  const seen = worldOf([
    [HERE, STONE],
    [UP, null],
    [plus(UP, UP), LAMP],
  ]);
  const movingIn = (cell: Position) =>
    new FaceBuilder(seen, shapes).facesOf([cell], HERE).moving;

  assert.deepEqual([...movingIn(plus(UP, UP))], [7]);
  assert.deepEqual([...movingIn(HERE)], []);
});

test("a floor is darker between walls than out in the open", () => {
  const onFloor = { x: 0, y: -1, z: 0 };

  assert.deepEqual(brightnessOf(floor(3), onFloor), [1, 1, 1, 1]);
  assert.deepEqual(brightnessOf(floor(0), onFloor), [0.6, 0.6, 0.6, 0.6]);
});

/** The way the first of some triangles faces. */
function facingOf(triangles: number[], position: number[]): Position {
  const [a, b, c] = triangles.slice(0, 3).map((corner) => {
    const [x = 0, y = 0, z = 0] = position.slice(corner * 3);
    return { x, y, z };
  }) as [Position, Position, Position];
  const [u, v] = [minus(b, a), minus(c, a)];
  return {
    x: u.y * v.z - u.z * v.y + 0,
    y: u.z * v.x - u.x * v.z + 0,
    z: u.x * v.y - u.y * v.x + 0,
  };
}

function minus(a: Position, b: Position): Position {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
}

test("a window shows its frame only where no other window goes on", () => {
  const FRAMED = 1;
  const [WINDOW, right] = [block("window"), { x: 1, y: 0, z: 0 }];
  const shownBeside = (other: NonNullable<Sight> | null) => {
    const seen = worldOf([
      [HERE, WINDOW],
      [right, other],
      ...SIDES.map((side): Place => [plus(HERE, side), null]).filter(
        ([{ x }]) => x !== right.x,
      ),
    ]);
    const quads = new FaceBuilder(seen, new BlockShapes(PACK)).facesAt(HERE);
    return quads
      .filter(({ direction }) => direction === "south")
      .map(({ tile }) => tile[0] === FRAMED);
  };

  assert.deepEqual(shownBeside(null), [true]);
  assert.deepEqual(shownBeside(STONE), [true]);
  assert.deepEqual(shownBeside(WINDOW), [false, false, true, true]);
});
