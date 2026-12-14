import { type Frustum, type Group, ShaderMaterial, type Vector3 } from "three";
import type { BlockShapes } from "../block-shapes.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import { CLEAR, type Quad } from "../shape.ts";
import { keyOf, type Position } from "../world.ts";
import { ORDER } from "./draw-order.ts";
import { FaceBuilder } from "./faces.ts";
import { cellsAlong, distanceAlong } from "./ray.ts";
import { originOf, type Pass, SECTION, Sections } from "./sections.ts";
import { PICTURE, type SheetPictures } from "./sheet-picture.ts";

// A face's light depends on the place in front of it, and on what's over that.
const AROUND = 2;
const ACROSS = SECTION + 2 * AROUND;
const REACH = 512;

export const vertexShader = /* glsl */ `
  attribute vec4 tile;
  attribute vec3 color;
  flat varying vec4 vTile;
  varying vec3 vColor;
  // Read inside the face, or the edge of a chest shows what's beside its piece.
  centroid varying vec2 vAt;

  void main() {
    vTile = tile;
    vColor = color;
    vAt = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const solidShader = /* glsl */ `
  flat varying vec4 vTile;
  varying vec3 vColor;
  centroid varying vec2 vAt;

  ${PICTURE}

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (shown.a < 0.5) discard;
    gl_FragColor = vec4(shown.rgb * vColor, 1.0);
  }
`;

const clearShader = /* glsl */ `
  flat varying vec4 vTile;
  varying vec3 vColor;
  centroid varying vec2 vAt;

  ${PICTURE}

  void main() {
    vec4 shown = picture(vTile, vAt);
    gl_FragColor = vec4(shown.rgb * vColor, shown.a);
  }
`;

/** What's seen in a section and just around it, looked up once for each place. */
class SightsAround {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly origin: Position;
  private readonly sights: Sight[] = [];
  private readonly isLookedUp = new Uint8Array(ACROSS ** 3);

  constructor(seen: Pick<SeenWorld, "blockAt">, origin: Position) {
    this.seen = seen;
    this.origin = origin;
  }

  blockAt(position: Position): Sight {
    const x = position.x - this.origin.x + AROUND;
    const y = position.y - this.origin.y + AROUND;
    const z = position.z - this.origin.z + AROUND;
    const i = x + ACROSS * (y + ACROSS * z);
    if (!this.isLookedUp[i]) {
      this.isLookedUp[i] = 1;
      this.sights[i] = this.seen.blockAt(position);
    }
    return this.sights[i];
  }
}

/** How the blocks look that turtles have seen. */
export function asSeen({ uniforms }: SheetPictures): Pass {
  const picture = { uniforms, vertexShader };
  const solid = new ShaderMaterial({ ...picture, fragmentShader: solidShader });
  const clear = new ShaderMaterial({
    ...picture,
    fragmentShader: clearShader,
    transparent: true,
    depthWrite: false,
  });
  return { materials: [solid, clear], order: ORDER.clearBlocks };
}

/** The blocks on the map as spectator mode draws them. */
export class BlockFaces {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly shapes: BlockShapes;
  private readonly sections: Sections;
  /** The places to draw in each section. */
  private readonly cells = new Map<string, Map<string, Position>>();

  constructor(
    seen: Pick<SeenWorld, "blockAt">,
    shapes: BlockShapes,
    passes: readonly Pass[],
  ) {
    this.seen = seen;
    this.shapes = shapes;
    this.sections = new Sections((origin) => {
      const around = new SightsAround(seen, origin);
      const cells = this.cells.get(keyOf(origin))?.values() ?? [];
      return new FaceBuilder(around, shapes).facesOf(cells, origin);
    }, passes);
  }

  get object(): Group {
    return this.sections.object;
  }

  changed(position: Position): void {
    const section = keyOf(originOf(position));
    const cells = this.cells.get(section) ?? new Map<string, Position>();
    this.cells.set(section, cells.set(keyOf(position), position));
    this.sections.cover({ low: position, high: position });
    this.sections.changed(position);
  }

  /**
   * Makes the meshes again that changed since the last time, and puts what's
   * see through in order for an eye, if there's one to do it for.
   */
  refresh(eye?: Vector3): void {
    this.sections.refresh(eye);
  }

  /** The animations on the blocks in view, which must be drawn already. */
  movingIn(view: Frustum): Set<number> {
    return this.sections.movingIn(view);
  }

  dispose(): void {
    this.sections.dispose();
  }

  /** The block that shows in some direction, or the place behind a dark wall. */
  pointedAt(eye: Vector3, toward: Vector3): Position | undefined {
    return this.firstAlong(eye, toward, REACH, () => true);
  }

  /** Whether nothing hides a place from an eye, apart from water and glass. */
  canSee(eye: Vector3, place: Vector3): boolean {
    const toward = place.clone().sub(eye);
    const reach = toward.length();
    const hides = ({ tile }: Quad) => tile[3] !== CLEAR;
    const first = this.firstAlong(eye, toward.normalize(), reach, hides);
    return !first || keyOf(first) === keyOf(place);
  }

  /** All the faces of what's at a position, hidden ones too. */
  wholeAt(position: Position): readonly Quad[] {
    return new FaceBuilder(this.seen, this.shapes).wholeAt(position);
  }

  private firstAlong(
    eye: Vector3,
    toward: Vector3,
    reach: number,
    counts: (quad: Quad) => boolean,
  ): Position | undefined {
    const builder = new FaceBuilder(this.seen, this.shapes);
    const isMet = (quad: Quad, cell: Position) => {
      const distance = distanceAlong(eye, toward, cell, quad) ?? Infinity;
      return distance < reach && counts(quad);
    };
    for (const cell of cellsAlong(eye, toward, reach)) {
      if (builder.facesAt(cell).some((quad) => isMet(quad, cell))) return cell;
      const walls = builder.unseenWallsOf(cell);
      const wall = walls.find(([quad, next]) => isMet(quad, next));
      if (wall) return wall[1];
    }
    return undefined;
  }
}
