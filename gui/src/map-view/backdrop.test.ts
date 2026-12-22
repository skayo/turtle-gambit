import assert from "node:assert/strict";
import { test } from "node:test";
import { Box3, Vector3 } from "three";
import { SEA_LEVEL } from "../world.ts";
import { Backdrop } from "./backdrop.ts";
import { HAZE } from "./haze.ts";
import { SheetPictures } from "./sheet-picture.ts";
import { WATER_FOG } from "./water.ts";

const SKY = { sun: [0, 0, 2, 0], clouds: ["# ", "  "] } as const;
const MAP = new Box3(new Vector3(0, 0, 0), new Vector3(1, 1, 1));

function surrounded(y: number, sky?: typeof SKY, isInWater = false): Backdrop {
  const backdrop = new Backdrop(sky, new SheetPictures([], []), {});
  backdrop.surround(new Vector3(0, y, 0), 0, MAP, isInWater);
  return backdrop;
}

test("there's haze over the sea and none deep underground", () => {
  surrounded(SEA_LEVEL);
  assert.equal(HAZE.haziness.value, 1);
  const [, , blueByDay] = HAZE.hazeColor.value.toArray();
  surrounded(SEA_LEVEL - 20);
  assert.equal(HAZE.haziness.value, 0);
  assert.ok(HAZE.hazeColor.value.b < (blueByDay ?? 0) / 4);
});

test("without the game's pictures the sky is empty", () => {
  assert.equal(surrounded(SEA_LEVEL, SKY).object.children.length, 2);
  assert.equal(surrounded(SEA_LEVEL).object.children.length, 1);
});

test("under water there's its own fog and no clouds, until the eye comes up", () => {
  const clouds = (backdrop: Backdrop) => backdrop.object.children[1]?.visible;
  const under = surrounded(SEA_LEVEL - 3, SKY, true);
  assert.equal(HAZE.isInWater.value, true);
  assert.deepEqual(HAZE.hazeColor.value, WATER_FOG);
  assert.equal(clouds(under), false);

  const over = surrounded(SEA_LEVEL, SKY);
  assert.equal(HAZE.isInWater.value, false);
  assert.notDeepEqual(HAZE.hazeColor.value, WATER_FOG);
  assert.equal(clouds(over), true);
});
