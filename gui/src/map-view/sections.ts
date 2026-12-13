import {
  BufferGeometry,
  Float32BufferAttribute,
  type Frustum,
  Group,
  Mesh,
  type ShaderMaterial,
  Sphere,
  Vector3,
} from "three";
import type { Region } from "../region.ts";
import { keyOf, type Position, plus } from "../world.ts";
import { type Faces, KINDS } from "./faces.ts";

export const SECTION = 16;

/** One way to draw every mesh, with a material for each of KINDS. */
export type Pass = {
  readonly materials: ShaderMaterial[];
  /** When its turn comes among what's see through. */
  readonly order: number;
};

type Section = {
  readonly origin: Position;
  readonly meshes: readonly Mesh<BufferGeometry, ShaderMaterial[]>[];
  moving: ReadonlySet<number>;
};

/**
 * Faces all over the map. Like the game, this keeps them in one mesh for each
 * section of 16 blocks, and makes it again when a block in or beside that
 * section changes.
 */
export class Sections {
  readonly object = new Group();

  private readonly facesIn: (origin: Position) => Faces;
  private readonly passes: readonly Pass[];
  private readonly sections = new Map<string, Section>();
  private readonly outdated = new Set<Section>();

  /** A section's faces are measured from its origin, the lowest corner. */
  constructor(facesIn: (origin: Position) => Faces, passes: readonly Pass[]) {
    this.facesIn = facesIn;
    this.passes = passes;
  }

  /** Has every section drawn from now on that a region reaches into. */
  cover({ low, high }: Region): void {
    const first = originOf(low);
    for (let { x } = first; x <= high.x; x += SECTION)
      for (let { y } = first; y <= high.y; y += SECTION)
        for (let { z } = first; z <= high.z; z += SECTION) {
          this.add({ x, y, z });
        }
  }

  /** A block changes the faces and the corners' light of all that touch it. */
  changed(position: Position): void {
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
      const faces = this.facesIn(section.origin);
      const geometry = geometryOf(faces);
      for (const mesh of section.meshes) {
        mesh.geometry.dispose();
        mesh.geometry = geometry;
      }
      section.moving = faces.moving;
    }
    this.outdated.clear();
  }

  /** The animations on the faces in view, which must be drawn already. */
  movingIn(view: Frustum): Set<number> {
    const moving = new Set<number>();
    for (const section of this.sections.values()) {
      if (section.moving.size === 0) continue;
      if (!section.meshes.some((mesh) => view.intersectsObject(mesh))) continue;
      for (const animation of section.moving) moving.add(animation);
    }
    return moving;
  }

  /** Gives back what the meshes take up, once they're off the map. */
  dispose(): void {
    for (const { meshes } of this.sections.values()) {
      for (const { geometry } of meshes) geometry.dispose();
    }
  }

  private add(origin: Position): void {
    const key = keyOf(origin);
    if (this.sections.has(key)) return;
    const geometry = new BufferGeometry();
    const meshes = this.passes.map(({ materials, order }) => {
      const mesh = new Mesh(geometry, materials);
      mesh.position.set(origin.x, origin.y, origin.z);
      mesh.renderOrder = order;
      return mesh;
    });
    this.object.add(...meshes);
    const section = { origin, meshes, moving: new Set<number>() };
    this.sections.set(key, section);
    this.outdated.add(section);
  }
}

export function originOf({ x, y, z }: Position): Position {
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
