import {
  type Box3,
  BufferAttribute,
  BufferGeometry,
  Group,
  Mesh,
  ShaderMaterial,
  type Vector3,
} from "three";
import {
  type Direction,
  plainBox,
  quadsOf,
  sideOf,
  WHITE,
  WHOLE_BLOCK,
} from "../shape.ts";
import { ORDER } from "./draw-order.ts";
import { MIRRORED } from "./mirror.ts";

const PIECE = { across: 12, tall: 4 };
const LOWEST = 191.83; // a block's middle is at a whole number
const SOUTH = -3.96;
const START = 1500; // leaves the sun clear of them, seen from near the middle of the map
const BLOCKS_A_SECOND = 0.6;
const LONGEST_MOVE_MS = 100;

/** How bright the game draws each side of a cloud. */
const SHADE: Record<Direction, number> = {
  up: 1,
  down: 0.7,
  north: 0.8,
  south: 0.8,
  east: 0.9,
  west: 0.9,
};
const SIDES = quadsOf([plainBox(...WHOLE_BLOCK)], [WHITE]);

/** The faces that show, with four entries in a row for each. */
export type CloudFaces = {
  /** The column and the row of the piece that a corner belongs to. */
  piece: number[];
  /** Which corner of the piece it is, with 0 for low and 1 for high. */
  corner: number[];
  shade: number[];
};

/**
 * The sides of every piece of cloud that has none beside it there. The picture
 * repeats, so its first column lies beside the last one.
 */
export function cloudFaces(rows: readonly string[]): CloudFaces {
  const faces: CloudFaces = { piece: [], corner: [], shade: [] };
  const isCloud = (column: number, row: number) => {
    const inRow = rows.at(row % rows.length) ?? "";
    return inRow.at(column % inRow.length) === "#";
  };
  rows.forEach((inRow, row) => {
    for (let column = 0; column < inRow.length; column++) {
      if (!isCloud(column, row)) continue;
      for (const { direction, corners } of SIDES) {
        const { x, y, z } = sideOf(direction);
        if (y === 0 && isCloud(column + x, row + z)) continue;
        for (const corner of corners) {
          faces.piece.push(column, row);
          faces.corner.push(...corner);
          faces.shade.push(SHADE[direction]);
        }
      }
    }
  });
  return faces;
}

const vertexShader = /* glsl */ `
  attribute vec2 piece;
  attribute float shade;
  uniform vec2 picture;
  uniform vec2 shift;
  uniform vec3 low;
  uniform vec3 high;
  uniform float day;
  varying vec3 vFromEye;
  flat varying float vShade;
  flat varying float vShown;

  const vec3 PIECE = vec3(${PIECE.across}, ${PIECE.tall}, ${PIECE.across});
  const vec2 LOST = vec2(260.0, 460.0);
  const float AROUND_MAP = 72.0;

  // How far off the map the view passes it, on its way down through a place.
  float offMap(vec3 place, vec3 toward) {
    toward.y = min(toward.y, -0.001);
    vec2 top = place.xz + toward.xz * (high.y - place.y) / toward.y;
    vec2 bottom = place.xz + toward.xz * (low.y - place.y) / toward.y;
    vec2 middle = (low.xz + high.xz) / 2.0;
    vec2 past = bottom - top;
    float nearest = clamp(dot(middle - top, past) / max(dot(past, past), 0.001), 0.0, 1.0);
    vec2 off = abs(top + past * nearest - middle) - (high.xz - low.xz) / 2.0;
    return length(max(off, 0.0));
  }

  void main() {
    // The picture repeats without end, and each piece is drawn where it's nearest.
    // Whole numbers keep two pieces that touch from drifting apart.
    vec2 eye = floor((cameraPosition.xz - shift) / PIECE.xz);
    vec2 nearest = mod(piece - eye + picture / 2.0, picture) - picture / 2.0 + eye;
    vec3 origin = vec3(shift.x, ${LOWEST}, shift.y);
    vec3 place = (vec3(nearest.x, 0.0, nearest.y) + position) * PIECE + origin;
    vec3 middle = vec3(nearest.x + 0.5, 0.5, nearest.y + 0.5) * PIECE + origin;

    // A piece fades as a whole, so that the clouds keep their edges.
    vec3 toMiddle = middle - cameraPosition;
    float isNear = 1.0 - smoothstep(LOST.x, LOST.y, length(toMiddle.xz));
    // The nearer it is to the eye, the more of the map its corners would cover.
    float covers = PIECE.x * 0.7 * (low.y - cameraPosition.y) / min(toMiddle.y, -0.001);
    float off = offMap(middle, toMiddle) - covers;
    float isClear = toMiddle.y < 0.0 ? smoothstep(0.0, AROUND_MAP, off) : 1.0;
    vShown = day * isNear * isClear;
    vShade = shade;
    vFromEye = place - cameraPosition;
    gl_Position = projectionMatrix * viewMatrix * vec4(place, 1.0);
  }
`;

const fragmentShader = /* glsl */ `
  varying vec3 vFromEye;
  flat varying float vShade;
  flat varying float vShown;

  const float OPACITY = 0.8;
  const vec2 AROUND_EYE = vec2(6.0, 40.0);

  void main() {
    float shown = vShown * smoothstep(AROUND_EYE.x, AROUND_EYE.y, length(vFromEye));
    if (shown < LEAST) discard;
    gl_FragColor = vec4(vec3(vShade), OPACITY * shown);
  }
`;

/**
 * The game's fancy clouds. They part where they would stand between the eye and
 * the map, which many people look at from above them.
 */
export class Clouds {
  readonly object = new Group();
  /** How far west they have drifted, in blocks. */
  drifted = 0;
  private readonly uniforms;
  private movedAt: number | undefined;

  constructor(rows: readonly string[]) {
    this.uniforms = {
      picture: { value: [rows[0]?.length ?? 0, rows.length] },
      shift: { value: [0, SOUTH] },
      low: { value: [0, 0, 0] },
      high: { value: [0, 0, 0] },
      day: { value: 0 },
    };
    const { uniforms } = this;
    const geometry = geometryOf(cloudFaces(rows));
    const shaders = { uniforms, vertexShader, fragmentShader };
    // As in the game, a cloud never shows through another one. What has faded
    // hides nothing.
    const nearest = new ShaderMaterial({
      ...shaders,
      defines: { LEAST: "0.5" },
      transparent: true,
      colorWrite: false,
    });
    const shown = new ShaderMaterial({
      ...shaders,
      defines: { LEAST: "0.01" },
      transparent: true,
      depthWrite: false,
    });
    for (const material of [nearest, shown]) {
      const mesh = new Mesh(geometry, material);
      mesh.layers.enable(MIRRORED);
      mesh.frustumCulled = false; // its shader puts it around the eye
      this.object.add(mesh);
    }
  }

  /**
   * Shows them to an eye at a moment, by so much daylight. A moment that never
   * changes keeps them still, and after a pause they go on from where they were.
   */
  surround(eye: Vector3, now: number, day: number, map: Box3): void {
    const { picture, shift, low, high, day: light } = this.uniforms;
    const passed = Math.min(now - (this.movedAt ?? now), LONGEST_MOVE_MS);
    this.movedAt = now;
    this.drifted += (Math.max(passed, 0) / 1000) * BLOCKS_A_SECOND;
    const wide = (picture.value[0] ?? 0) * PIECE.across;
    shift.value[0] = -((START + this.drifted) % wide);
    low.value = map.min.toArray();
    high.value = map.max.toArray();
    light.value = day;
    this.object.visible = day > 0;
    // Through water and glass they show only if they're drawn first.
    const isUnder = eye.y < LOWEST;
    this.object.children.forEach((mesh, i) => {
      const order = isUnder ? ORDER.cloudsAbove : ORDER.cloudsBelow;
      mesh.renderOrder = order + i / 2;
    });
  }
}

function geometryOf({ piece, corner, shade }: CloudFaces): BufferGeometry {
  const geometry = new BufferGeometry();
  const floats = (numbers: number[], size: number) =>
    new BufferAttribute(new Float32Array(numbers), size);
  geometry.setAttribute("position", floats(corner, 3));
  geometry.setAttribute("piece", floats(piece, 2));
  geometry.setAttribute("shade", floats(shade, 1));
  geometry.setIndex(
    Array.from({ length: shade.length / 4 }, (_, face) =>
      [0, 1, 2, 0, 2, 3].map((i) => face * 4 + i),
    ).flat(),
  );
  return geometry;
}
