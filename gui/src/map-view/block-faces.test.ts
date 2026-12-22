import assert from "node:assert/strict";
import { test } from "node:test";
import { Frustum, type Mesh, PerspectiveCamera, Vector3 } from "three";
import { BlockShapes } from "../block-shapes.ts";
import { NO_PACK, type PackIndex } from "../pack-index.ts";
import { SeenWorld } from "../seen-world.ts";
import { CLEAR, plainBox, WHOLE_BLOCK } from "../shape.ts";
import { type Position, plus, SIDES } from "../world.ts";
import { asSeen, BlockFaces } from "./block-faces.ts";
import { FaceBuilder } from "./faces.ts";
import { SheetPictures } from "./sheet-picture.ts";
import { SunShadows } from "./sun-shadows.ts";

const PACK: PackIndex = {
  ...NO_PACK,
  blocks: { glass: [0, 0], "minecraft:lantern": [0, 0] },
  rules: [{ variants: [{ state: "", choices: [{ model: 0 }] }] }],
  models: [[0, 0]],
  shapes: [[plainBox(...WHOLE_BLOCK)]],
  tiles: [[1, 0, 1, CLEAR]],
};

const STONE = { name: "stone", state: {} };
const GLASS = { name: "glass", state: {} };
const LANTERN = { name: "minecraft:lantern", state: {} };
const FLOOR: Position = { x: 900, y: -54, z: 40 };
const CEILING: Position = { x: 900, y: -52, z: 40 };
const TUNNEL: Position = { x: 900, y: -53, z: 40 };

function emptyMap(): { seen: SeenWorld; faces: BlockFaces } {
  const seen = new SeenWorld();
  const shapes = new BlockShapes(PACK);
  const passes = [asSeen(new SheetPictures([], []), new SunShadows().uniforms)];
  return { seen, faces: new BlockFaces(seen, shapes, passes) };
}

test("a mesh holds the faces of its own blocks, also beside other meshes", () => {
  const { seen, faces } = emptyMap();
  const cells: Position[] = [];
  let seed = 1;
  for (let x = 14; x < 18; x++)
    for (let y = 60; y < 84; y++)
      for (let z = 14; z < 34; z++) {
        seed = (seed * 48271) % 2147483647; // as good as random
        const kind = seed % 5;
        if (kind === 0) continue; // where no turtle has looked
        const cell = { x, y, z };
        cells.push(cell);
        seen.see(cell, kind === 1 ? STONE : null);
        faces.changed(cell);
      }

  faces.refresh();

  const builder = new FaceBuilder(seen, new BlockShapes(PACK));
  for (const { position: origin, geometry } of faces.object
    .children as Mesh[]) {
    const isIn = (cell: Position) =>
      (["x", "y", "z"] as const).every(
        (axis) => Math.floor((cell[axis] - origin[axis]) / 16) === 0,
      );
    const { color } = builder.facesOf(cells.filter(isIn), origin);
    const { array } = geometry.getAttribute("color");
    assert.deepEqual(array, new Float32Array(color));
  }
});

test("only what gives light glows, by how much it gives, and nothing white", () => {
  const glowOf = (name: string) => {
    const { seen, faces } = emptyMap();
    seen.see(TUNNEL, { name, state: {} });
    faces.changed(TUNNEL);
    for (const side of SIDES) {
      seen.see(plus(TUNNEL, side), null);
      faces.changed(plus(TUNNEL, side));
    }
    faces.refresh();
    const meshes = faces.object.children as Mesh[];
    return Math.max(
      ...meshes.flatMap(({ geometry }) => [
        ...geometry.getAttribute("glow").array,
      ]),
    );
  };
  assert.deepEqual(glowOf("minecraft:lantern"), 1);
  assert.deepEqual(glowOf("minecraft:magma_block"), Math.fround(0.2));
  assert.deepEqual(glowOf("minecraft:white_wool"), 0);
  assert.deepEqual(glowOf("minecraft:quartz_block"), 0);
});

test("a glow is drawn only with something in view that gives light", () => {
  const { seen, faces } = emptyMap();
  const see = (cell: Position, sight: typeof STONE | null) => {
    seen.see(cell, sight);
    faces.changed(cell);
    faces.refresh();
  };
  const camera = new PerspectiveCamera(70, 1, 0.1, 1000);
  camera.position.set(900, -53, 60);
  const isAny = () => {
    faces.object.updateMatrixWorld();
    camera.updateMatrixWorld();
    const { projectionMatrix, matrixWorldInverse } = camera;
    const toView = projectionMatrix.clone().multiply(matrixWorldInverse);
    return faces.hasGlowIn(new Frustum().setFromProjectionMatrix(toView));
  };
  for (const side of SIDES) see(plus(TUNNEL, side), null);
  see(TUNNEL, STONE);
  assert.equal(isAny(), false);
  see(TUNNEL, LANTERN);
  assert.equal(isAny(), true);
  camera.rotation.y = Math.PI;
  assert.equal(isAny(), false);
  camera.rotation.y = 0;
  see(TUNNEL, null);
  assert.equal(isAny(), false);
});

test("a lamp lights the meshes around it as if it had always been there", () => {
  const cells: Position[] = [];
  for (let x = 0; x < 40; x++)
    for (let z = 14; z < 18; z++) {
      cells.push({ x, y: -2, z }, { x, y: -1, z }, { x, y: 0, z });
    }
  const map = (lamp: boolean) => {
    const { seen, faces } = emptyMap();
    const see = (cell: Position, sight: typeof STONE | null) => {
      seen.see(cell, sight);
      faces.changed(cell);
    };
    for (const cell of cells) see(cell, cell.y === -2 ? STONE : null);
    const place = { x: 17, y: -1, z: 15 };
    if (lamp) see(place, LANTERN);
    faces.refresh();
    const lights = () =>
      (faces.object.children as Mesh[]).map(({ geometry, position }) => [
        position.toArray().join(),
        [...geometry.getAttribute("light").array],
      ]);
    return { faces, see, lights, place };
  };
  const later = map(false);
  const dark = later.lights();
  assert.deepEqual(later.faces.lightAt(later.place).lamps, 0);

  later.see(later.place, LANTERN);
  later.faces.refresh();
  assert.deepEqual(later.lights(), map(true).lights());
  assert.equal(later.faces.lightAt(later.place).lamps, 15);

  later.see(later.place, null);
  later.faces.refresh();
  assert.deepEqual(later.lights(), dark);
});

test("the pointer looks through a tunnel's ceiling and finds its floor", () => {
  const { seen, faces } = emptyMap();
  seen.see(FLOOR, STONE);
  seen.see(CEILING, STONE);
  seen.see(TUNNEL, null);
  const [above, below] = [
    new Vector3(900, 0, 40),
    new Vector3(900.2, -60, 40.2),
  ];

  assert.deepEqual(faces.pointedAt(above, new Vector3(0, -1, 0)), FLOOR);
  assert.deepEqual(faces.pointedAt(below, new Vector3(0, 1, 0)), CEILING);
  assert.equal(faces.pointedAt(above, new Vector3(0, 1, 0)), undefined);
});

test("the pointer finds whatever shows first, a block or a dark wall", () => {
  const { seen, faces } = emptyMap();
  const at = (x: number): Position => ({ ...TUNNEL, x });
  const pointedAt = () =>
    faces.pointedAt(new Vector3(890, -53, 40), new Vector3(1, 0, 0));

  seen.see(at(903), null);
  seen.see(at(904), STONE);
  assert.deepEqual(pointedAt(), at(904));

  seen.see(at(900), null);
  assert.deepEqual(pointedAt(), at(901));
  assert.equal(faces.wholeAt(at(901)).length, 6);
});

test("a floor above a tunnel hides what's in it, and plain rock doesn't", () => {
  const { seen, faces } = emptyMap();
  const turtle = new Vector3(900, -53, 40);
  const eye = new Vector3(900.3, -48, 40.2);
  seen.see(TUNNEL, null);
  seen.see(CEILING, STONE);
  assert.equal(faces.canSee(eye, turtle), true);

  seen.see({ ...CEILING, y: -51 }, null);
  assert.equal(faces.canSee(eye, turtle), false);
  assert.equal(faces.canSee(eye, new Vector3(900, -52, 40)), true);
});

test("a dark wall hides what's behind it, and not what's in front", () => {
  const { seen, faces } = emptyMap();
  const turtle = new Vector3(900, -53, 40);
  seen.see(TUNNEL, null);
  seen.see({ ...TUNNEL, z: 43 }, null);

  assert.equal(faces.canSee(new Vector3(900, -53, 41), turtle), true);
  assert.equal(faces.canSee(new Vector3(900, -53, 43), turtle), false);
});

test("glass hides nothing, and the pointer still finds it", () => {
  const { seen, faces } = emptyMap();
  const turtle = new Vector3(900, -53, 40);
  const eye = new Vector3(900, -53, 43);
  const at = (z: number): Position => ({ ...TUNNEL, z });
  for (const z of [40, 42, 43]) seen.see(at(z), null);
  seen.see(at(41), GLASS);

  assert.equal(faces.canSee(eye, turtle), true);
  assert.deepEqual(faces.pointedAt(eye, new Vector3(0, 0, -1)), at(41));
});

test("a wall right at the eye doesn't show, and the pointer looks past it", () => {
  const { seen, faces } = emptyMap();
  const at = (x: number): Position => ({ ...TUNNEL, x });
  seen.see(at(890), STONE);
  seen.see(at(891), null);
  seen.see(at(900), null);

  const eye = new Vector3(899.5, -53, 40);

  assert.deepEqual(faces.pointedAt(eye, new Vector3(-1, 0, 0)), at(890));
});
