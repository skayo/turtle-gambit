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
import { ClearFaces } from "./clear-faces.ts";
import { type Faces, KINDS } from "./faces.ts";
import { isOutdoors } from "./lighting.ts";

export const SECTION = 16;
const MIDDLE = new Vector3(SECTION / 2, SECTION / 2, SECTION / 2);
/** So long a frame may take for new meshes, or a map that opens would freeze. */
const MAKING_MS = 20;

/** One way to draw every mesh, with a material for each of KINDS. */
export type Pass = {
  readonly materials: ShaderMaterial[];
  /** When its turn comes, from `draw-order.ts`. Nearer sections come later in it. */
  readonly order: number;
  /** Whether it shows how bright each place is. */
  readonly isLit?: true;
  /** Which cameras see it, if it's not only the view's own. */
  readonly layers?: readonly number[];
  /** Whether it leaves out the sections where nothing is outdoors. */
  readonly isOnlyOutdoors?: true;
  /** Whether it leaves out the sections where the sea doesn't end. */
  readonly isOnlySeaEnd?: true;
};

type Section = {
  readonly origin: Position;
  readonly meshes: readonly Mesh<BufferGeometry, ShaderMaterial[]>[];
  moving: ReadonlySet<number>;
  clear: ClearFaces | undefined;
  isOutdoors: boolean;
  hasGlow: boolean;
  hasSeaEnd: boolean;
};

/**
 * Faces all over the map. Like the game, this keeps them in one mesh for each
 * section of 16 blocks, and makes it again when a block in or beside that
 * section changes.
 */
export class Sections {
  readonly object = new Group();

  private readonly facesIn: (origin: Position) => Faces;
  private readonly lightIn: (origin: Position) => number[];
  private readonly passes: readonly Pass[];
  private readonly sections = new Map<string, Section>();
  private readonly outdated = new Set<Section>();
  /** Those whose light changed. */
  private readonly relit = new Set<Section>();
  private outdoorChanges = 0;

  /**
   * A section's faces are measured from its origin, the lowest corner. `lightIn`
   * tells the new `light` of the faces that were made there last.
   */
  constructor(
    facesIn: (origin: Position) => Faces,
    passes: readonly Pass[],
    lightIn: (origin: Position) => number[] = () => [],
  ) {
    this.facesIn = facesIn;
    this.lightIn = lightIn;
    this.passes = passes;
  }

  /** How often a section has changed so far with something outdoors in it. */
  get changesOutdoors(): number {
    return this.outdoorChanges;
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

  /** A block changes the faces and the soft corners of all that touch it. */
  changed(position: Position): void {
    const around = { low: position, high: position };
    for (const section of this.near(around, 1)) this.outdated.add(section);
  }

  /** The light in a place shows on faces up to two blocks away. */
  lightChanged(within: Region): void {
    for (const section of this.near(within, 2)) this.relit.add(section);
  }

  /** Whether some that changed are left for the next time. */
  get isBehind(): boolean {
    return this.outdated.size > 0;
  }

  /**
   * Makes the sections again that changed since the last time. For an eye, it puts
   * what's see through in order, and if there's much to make, it starts with the
   * nearest and leaves the rest for the next time.
   */
  refresh(eye?: Vector3): void {
    const until = eye ? performance.now() + MAKING_MS : Infinity;
    for (const section of eye ? this.nearestFirst(eye) : this.outdated) {
      this.outdated.delete(section);
      const faces = this.facesIn(section.origin);
      const geometry = geometryOf(faces);
      for (const mesh of section.meshes) {
        mesh.geometry.dispose();
        mesh.geometry = geometry;
      }
      section.moving = faces.moving;
      section.hasGlow = faces.glow.some((glow) => glow > 0);
      section.hasSeaEnd = faces.triangles.seaEnd.length > 0;
      section.clear = new ClearFaces(faces);
      this.noteDaylight(section, faces.light);
      this.relit.delete(section);
      if (performance.now() > until) break;
    }
    for (const section of this.relit) {
      const light = section.meshes[0]?.geometry.getAttribute("light");
      if (this.outdated.has(section) || !light) continue;
      const levels = this.lightIn(section.origin);
      (light.array as Float32Array).set(levels);
      light.needsUpdate = true;
      this.noteDaylight(section, levels);
    }
    this.relit.clear();
    if (eye)
      for (const section of this.sections.values()) this.sort(section, eye);
  }

  private nearestFirst(eye: Vector3): Section[] {
    const { outdated } = this;
    const away = new Map(
      [...outdated].map((section) => [section, awayFrom(eye, section)]),
    );
    return [...outdated].sort(
      (a, b) => (away.get(a) ?? 0) - (away.get(b) ?? 0),
    );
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

  /** Whether anything in view may give light. */
  hasGlowIn(view: Frustum): boolean {
    return [...this.sections.values()].some(
      ({ hasGlow, meshes: [mesh] }) =>
        hasGlow && mesh !== undefined && view.intersectsObject(mesh),
    );
  }

  /** Gives back what the meshes take up, once they're off the map. */
  dispose(): void {
    for (const { meshes } of this.sections.values()) {
      for (const { geometry } of meshes) geometry.dispose();
    }
  }

  /** The sections with anything in a region or so many blocks beside it. */
  private *near({ low, high }: Region, room: number): Generator<Section> {
    const first = originOf(plus(low, { x: -room, y: -room, z: -room }));
    const last = plus(high, { x: room, y: room, z: room });
    for (let { x } = first; x <= last.x; x += SECTION)
      for (let { y } = first; y <= last.y; y += SECTION)
        for (let { z } = first; z <= last.z; z += SECTION) {
          const section = this.sections.get(keyOf({ x, y, z }));
          if (section) yield section;
        }
  }

  /** Takes the new `light` of a section, whose faces may have changed as well. */
  private noteDaylight(section: Section, light: readonly number[]): void {
    const wasOutdoors = section.isOutdoors;
    const top = section.origin.y + SECTION;
    section.isOutdoors = light.some(
      (sky, i) => i % 3 === 1 && isOutdoors(sky, light[i + 1] ?? 0, top),
    );
    if (wasOutdoors || section.isOutdoors) this.outdoorChanges++;
    section.meshes.forEach((mesh, pass) => {
      const { isOnlyOutdoors, isOnlySeaEnd } = this.passes[pass] ?? {};
      mesh.visible =
        (section.isOutdoors || !isOnlyOutdoors) &&
        (section.hasSeaEnd || !isOnlySeaEnd);
    });
  }

  private sort(section: Section, eye: Vector3): void {
    const { origin, meshes, clear } = section;
    const inSection = eye.clone().sub(origin);
    const away = awayFrom(eye, section);
    // three.js would go by how deep in the view each section is, which puts some
    // that lie side by side in the wrong order.
    meshes.forEach((mesh, pass) => {
      mesh.renderOrder = (this.passes[pass]?.order ?? 0) + 1 / (1 + away);
    });

    const triangles = clear?.sortedFrom(inSection);
    const index = meshes[0]?.geometry.index;
    if (!clear || !triangles || !index) return;
    index.array.set(triangles, clear.start); // in the geometry all passes share
    index.needsUpdate = true;
  }

  private add(origin: Position): void {
    const key = keyOf(origin);
    if (this.sections.has(key)) return;
    const geometry = new BufferGeometry();
    const meshes = this.passes.map(({ materials, order, layers = [0] }) => {
      const mesh = new Mesh(geometry, materials);
      mesh.position.set(origin.x, origin.y, origin.z);
      mesh.renderOrder = order;
      mesh.layers.disableAll();
      for (const layer of layers) mesh.layers.enable(layer);
      return mesh;
    });
    this.object.add(...meshes);
    const moving = new Set<number>();
    const section = {
      origin,
      meshes,
      moving,
      clear: undefined,
      isOutdoors: false,
      hasGlow: false,
      hasSeaEnd: false,
    };
    this.sections.set(key, section);
    this.outdated.add(section);
  }
}

/** How far the middle of a section is from an eye. */
function awayFrom(eye: Vector3, { origin }: Section): number {
  return eye.clone().sub(origin).distanceTo(MIDDLE);
}

export function originOf({ x, y, z }: Position): Position {
  const floor = (n: number) => Math.floor(n / SECTION) * SECTION;
  return { x: floor(x), y: floor(y), z: floor(z) };
}

function geometryOf(faces: Faces) {
  const { position, uv, tile, color, light, triangles } = faces;
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(position, 3));
  geometry.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  geometry.setAttribute("tile", new Float32BufferAttribute(tile, 4));
  geometry.setAttribute("color", new Float32BufferAttribute(color, 3));
  geometry.setAttribute("light", new Float32BufferAttribute(light, 3));
  geometry.setAttribute("facing", new Float32BufferAttribute(faces.facing, 3));
  geometry.setAttribute("glow", new Float32BufferAttribute(faces.glow, 1));
  geometry.setIndex(KINDS.flatMap((kind) => triangles[kind]));
  let start = 0;
  KINDS.forEach((kind, material) => {
    const { length } = triangles[kind];
    if (length > 0) geometry.addGroup(start, length, material);
    start += length;
  });
  geometry.boundingSphere = new Sphere(MIDDLE, SECTION);
  return geometry;
}
