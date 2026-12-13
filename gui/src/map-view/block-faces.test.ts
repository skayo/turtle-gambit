import assert from "node:assert/strict";
import { test } from "node:test";
import { Texture, Vector3 } from "three";
import { BlockShapes } from "../block-shapes.ts";
import { SeenWorld } from "../seen-world.ts";
import type { Position } from "../world.ts";
import { BlockFaces } from "./block-faces.ts";

const NO_PACK = {
  names: {},
  items: {},
  blockItems: {},
  upgrades: {},
  blocks: {},
  rules: [],
  models: [],
  shapes: [],
  tiles: [],
};
const STONE = { name: "stone", state: {} };
const FLOOR: Position = { x: 900, y: -54, z: 40 };
const CEILING: Position = { x: 900, y: -52, z: 40 };
const TUNNEL: Position = { x: 900, y: -53, z: 40 };

test("the pointer looks through a tunnel's ceiling and finds its floor", () => {
  const seen = new SeenWorld();
  const faces = new BlockFaces(seen, new BlockShapes(NO_PACK), new Texture());
  seen.see(FLOOR, STONE);
  seen.see(CEILING, STONE);
  seen.see(TUNNEL, null);
  const [above, below] = [
    new Vector3(900, 0, 40),
    new Vector3(900.2, -60, 40.2),
  ];

  assert.deepEqual(faces.blockAt(above, new Vector3(0, -1, 0)), FLOOR);
  assert.deepEqual(faces.blockAt(below, new Vector3(0, 1, 0)), CEILING);
  assert.equal(faces.blockAt(above, new Vector3(0, 1, 0)), undefined);
});
