import {
  BufferGeometry,
  Float32BufferAttribute,
  type Frustum,
  Group,
  Mesh,
  ShaderMaterial,
  Sphere,
  Vector3,
} from "three";
import type { BlockShapes } from "../block-shapes.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import { CLEAR, type Quad } from "../shape.ts";
import { keyOf, type Position, plus } from "../world.ts";
import { FaceBuilder, type Faces, KINDS } from "./faces.ts";
import { cellsAlong, distanceAlong } from "./ray.ts";
import { PICTURE, type SheetPictures } from "./sheet-picture.ts";

const SECTION = 16;
// A face's light depends on the place in front of it, and on what's over that.
const AROUND = 2;
const ACROSS = SECTION + 2 * AROUND;
const REACH = 512;

type Section = {
  readonly origin: Position;
  readonly cells: Map<string, Position>;
  readonly mesh: Mesh<BufferGeometry, ShaderMaterial[]>;
  moving: ReadonlySet<number>;
};

const vertexShader = /* glsl */ `
  attribute vec4 tile;
  attribute vec3 color;
  flat varying vec4 vTile;
  varying vec3 vColor;
  varying vec2 vAt;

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
  varying vec2 vAt;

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
  varying vec2 vAt;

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

/**
 * The blocks on the map as spectator mode draws them. Like the game, it keeps
 * one mesh for each section of 16 blocks, and makes it again when a block in or
 * beside that section changes.
 */
export class BlockFaces {
  readonly object = new Group();

  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly shapes: BlockShapes;
  private readonly materials: ShaderMaterial[];
  private readonly sections = new Map<string, Section>();
  private readonly outdated = new Set<Section>();

  constructor(
    seen: Pick<SeenWorld, "blockAt">,
    shapes: BlockShapes,
    { uniforms }: SheetPictures,
  ) {
    this.seen = seen;
    this.shapes = shapes;
    this.materials = [
      new ShaderMaterial({
        uniforms,
        vertexShader,
        fragmentShader: solidShader,
      }),
      new ShaderMaterial({
        uniforms,
        vertexShader,
        fragmentShader: clearShader,
        transparent: true,
        depthWrite: false,
      }),
    ];
  }

  changed(position: Position): void {
    this.sectionAround(position).cells.set(keyOf(position), position);

    // A block changes the faces and the corners' light of all that touch it.
    const ends = [-1, 1];
    for (const x of ends)
      for (const y of ends)
        for (const z of ends) {
          const origin = originOf(plus(position, { x, y, z }));
          const section = this.sections.get(keyOf(origin));
          if (section) this.outdated.add(section);
        }
  }

  /** Makes the sections again that changed since the last time. */
  refresh(): void {
    for (const section of this.outdated) {
      const { origin, cells, mesh } = section;
      const around = new SightsAround(this.seen, origin);
      const builder = new FaceBuilder(around, this.shapes);
      const faces = builder.facesOf(cells.values(), origin);
      mesh.geometry.dispose();
      mesh.geometry = geometryOf(faces);
      section.moving = faces.moving;
    }
    this.outdated.clear();
  }

  /** The animations on the blocks in view, which must be drawn already. */
  movingIn(view: Frustum): Set<number> {
    const moving = new Set<number>();
    for (const section of this.sections.values()) {
      if (section.moving.size === 0) continue;
      if (!view.intersectsObject(section.mesh)) continue;
      for (const animation of section.moving) moving.add(animation);
    }
    return moving;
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

  private sectionAround(position: Position): Section {
    const origin = originOf(position);
    const key = keyOf(origin);
    const known = this.sections.get(key);
    if (known) return known;

    const mesh = new Mesh(new BufferGeometry(), this.materials);
    mesh.position.set(origin.x, origin.y, origin.z);
    this.object.add(mesh);
    const section = {
      origin,
      cells: new Map(),
      mesh,
      moving: new Set<number>(),
    };
    this.sections.set(key, section);
    return section;
  }
}

function originOf({ x, y, z }: Position): Position {
  const floor = (n: number) => Math.floor(n / SECTION) * SECTION;
  return { x: floor(x), y: floor(y), z: floor(z) };
}

function geometryOf({ position, uv, tile, color, triangles }: Faces) {
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(position, 3));
  geometry.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  geometry.setAttribute("tile", new Float32BufferAttribute(tile, 4));
  geometry.setAttribute("color", new Float32BufferAttribute(color, 3));
  geometry.setIndex(KINDS.flatMap((kind) => triangles[kind]));
  let start = 0;
  KINDS.forEach((kind, material) => {
    const { length } = triangles[kind];
    if (length > 0) geometry.addGroup(start, length, material);
    start += length;
  });
  const middle = SECTION / 2;
  geometry.boundingSphere = new Sphere(
    new Vector3(middle, middle, middle),
    SECTION,
  );
  return geometry;
}
