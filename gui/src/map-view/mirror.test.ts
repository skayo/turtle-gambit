import assert from "node:assert/strict";
import { test } from "node:test";
import {
  type Camera,
  PerspectiveCamera,
  Scene,
  Vector3,
  Vector4,
  type WebGLRenderer,
} from "three";
import { lookFromBelow, Mirror } from "./mirror.ts";
import { SEA_SURFACE } from "./water.ts";

function eyeAt(x: number, y: number, z: number): PerspectiveCamera {
  const eye = new PerspectiveCamera(70, 1.6, 0.1, 100_000);
  eye.position.set(x, y, z);
  eye.lookAt(0, 63, 0);
  eye.setViewOffset(1440, 900, 100, 0, 1440, 900); // beside the page's list
  eye.updateMatrixWorld();
  return eye;
}

const EYE = eyeAt(15, 70, 23);
const BELOW = new PerspectiveCamera();
lookFromBelow(BELOW, EYE);

/** Where a camera sees a place, from -1 to 1 across and up. */
function seenAt(camera: Camera, place: Vector3): [number, number] {
  const { x, y } = place.clone().project(camera);
  return [Number(x.toFixed(6)), Number(y.toFixed(6))];
}

test("the sea mirrors a place where the eye would see it upside down", () => {
  for (const [x, up, z] of [
    [0, 0, 0],
    [0, 9, 0],
    [7, 2.5, 4],
  ] as const) {
    const there = new Vector3(x, SEA_SURFACE + up, z);
    const inWater = new Vector3(x, SEA_SURFACE - up, z);
    const [across, height] = seenAt(EYE, inWater);
    assert.deepEqual(seenAt(BELOW, there), [-across, height]);
  }
});

test("the sea mirrors nothing that's under water", () => {
  const isMirrored = (up: number, z = 0) => {
    const place = new Vector4(0, SEA_SURFACE + up, z, 1);
    place.applyMatrix4(BELOW.matrixWorldInverse);
    place.applyMatrix4(BELOW.projectionMatrix);
    return place.z > -place.w && place.z < place.w;
  };
  for (const up of [-20, -1, -0.01]) assert.equal(isMirrored(up), false);
  for (const up of [0.01, 1, 12]) assert.equal(isMirrored(up), true);
  assert.equal(isMirrored(130, -567), true); // a cloud
});

test("nothing is drawn for the mirror while the eye is under the sea", () => {
  let times = 0;
  const renderer = {
    getDrawingBufferSize: () => ({ width: 2880, height: 1800 }),
    setRenderTarget: () => {},
    render: () => times++,
  } as unknown as WebGLRenderer;
  const mirror = new Mirror();
  mirror.refresh(renderer, new Scene(), eyeAt(34, 34, -4));
  assert.equal(times, 0);
  mirror.refresh(renderer, new Scene(), EYE);
  assert.equal(times, 1);
});
