import assert from "node:assert/strict";
import { test } from "node:test";
import { tintOf } from "./tints.ts";

test("a banner has the color of its dye, on the floor and on a wall", () => {
  const tintOfBlock = (name: string) =>
    tintOf({ name, state: {} }).map((channel) => Math.round(channel * 255));

  assert.deepEqual(tintOfBlock("minecraft:red_banner"), [176, 46, 38]);
  assert.deepEqual(tintOfBlock("minecraft:red_wall_banner"), [176, 46, 38]);
  assert.deepEqual(
    tintOfBlock("minecraft:light_blue_wall_banner"),
    [58, 179, 218],
  );
  assert.deepEqual(tintOfBlock("mod:colony_banner"), [255, 255, 255]);
});

test("XyCraft colors its crystals by the end of their block's name", () => {
  const tintOfBlock = (name: string) => tintOf({ name, state: {} });

  assert.deepEqual(tintOfBlock("xycraft_world:storage_red"), [1, 0, 0]);
  assert.deepEqual(tintOfBlock("xycraft_world:storage_light"), [1, 1, 1]);
  assert.deepEqual(tintOfBlock("mod:storage_red"), [1, 1, 1]);
});
