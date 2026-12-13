import type { Point } from "./shape.ts";

const GROUND =
  /stone|slate|tuff|granite|diorite|andesite|dirt|gravel|(^|_)sand|bedrock/;

/** A color for a block without a picture, the same one every time. */
export function colorOf(id: string): Point {
  const isGround = GROUND.test(id) && !/_ore$|redstone/.test(id);
  if (isGround) return [0.54, 0.54, 0.55];
  let hash = 0;
  for (const letter of id) hash = (hash * 31 + letter.charCodeAt(0)) | 0;
  return ofHue(Math.abs(hash) % 360);
}

function ofHue(hue: number): Point {
  const channel = (offset: number) => {
    const step = (offset + hue / 30) % 12;
    return 0.55 - 0.27 * Math.max(Math.min(step - 3, 9 - step, 1), -1);
  };
  return [channel(0), channel(8), channel(4)];
}
