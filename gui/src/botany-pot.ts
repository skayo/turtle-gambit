import type { InPot } from "./pack-index.ts";
import { type Point, type Quad, type Turn, turnedQuad } from "./shape.ts";
import type { Block } from "./world.ts";

const USUAL_SCALE: Point = [0.625, 0.625, 0.625];
/** How much lower a soil is than a plant's block would be. */
const SOIL_HEIGHT = 0.6375;
const SOIL_TOP = USUAL_SCALE[1] * SOIL_HEIGHT;

const TURN_OF_SOIL: Record<string, Turn> = {
  north: { y: 2 },
  east: { y: 3 },
  south: {},
  west: { y: 1 },
};

/** The items in one of Botany Pots' pots. Without soil, nothing grows there. */
export function itemsIn({
  name,
  state: { soil, seed },
}: Block): { soil: string; seed: string | undefined } | undefined {
  if (!soil || !/^botanypots:\w+_pot$/.test(name)) return undefined;
  return { soil: String(soil), seed: seed ? String(seed) : undefined };
}

/** The faces of a soil, out of those of its block. It turns with the pot. */
export function soilIn(
  { onlyTop, scale = USUAL_SCALE }: InPot,
  quads: readonly Quad[],
  facing: unknown,
): Quad[] {
  const [x, y, z] = scale;
  return quads
    .filter(({ hiddenFrom }) => !onlyTop || !hiddenFrom || hiddenFrom === "up")
    .map((quad) => turnedQuad(quad, TURN_OF_SOIL[String(facing)] ?? {}))
    .map((quad) => shrunk(quad, [x, y * SOIL_HEIGHT, z], 0));
}

/** The faces of a plant, whose blocks stand on each other and on the soil. */
export function plantIn(
  plant: readonly InPot[],
  quadsOf: (piece: InPot) => readonly Quad[],
): Quad[] {
  let height = SOIL_TOP;
  return plant.flatMap((piece) => {
    const { scale = USUAL_SCALE, lift = 0, x = 0 } = piece;
    const floor = height + lift * scale[1];
    height = floor + scale[1];
    return quadsOf(piece).map((quad) =>
      shrunk(turnedQuad(quad, { x }), scale, floor),
    );
  });
}

/** The mod draws all of it as bright as its top, and no neighbor darkens it. */
function shrunk(
  { seamless, ...quad }: Quad,
  [x, y, z]: Point,
  floor: number,
): Quad {
  return {
    ...quad,
    corners: quad.corners.map((corner) => [
      0.5 + (corner[0] - 0.5) * x,
      floor + corner[1] * y,
      0.5 + (corner[2] - 0.5) * z,
    ]),
    hiddenFrom: null,
    isEvenlyLit: true,
    staysBright: true,
  };
}
