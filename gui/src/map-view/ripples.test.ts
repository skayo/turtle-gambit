import assert from "node:assert/strict";
import { test } from "node:test";
import { Ripples } from "./ripples.ts";

/** How far the ripples have moved after the map was drawn at these moments. */
function movedAfter(moments: readonly number[]): number {
  const ripples = new Ripples();
  for (const now of moments) ripples.moveTo(now);
  return Number(ripples.uniforms.rippled.value.toFixed(6));
}

test("the ripples move on with the time between two frames", () => {
  assert.equal(movedAfter([5000, 5016, 5050]), 0.05);
});

test("they go on from where they were after a pause, and never jump", () => {
  assert.equal(movedAfter([5000, 5050]), 0.05);
  assert.equal(movedAfter([5000, 5050, 905_050]), 0.15);
});

test("they stand still for someone who wants less motion", () => {
  assert.equal(movedAfter([0, 0, 0]), 0);
  assert.equal(movedAfter([5000, 5050, 0, 0]), 0.05);
});
