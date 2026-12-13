import {
  BufferGeometry,
  Float32BufferAttribute,
  Group,
  Mesh,
  ShaderMaterial,
  Sphere,
  type Texture,
  Vector3,
} from "three";
import type { SeenWorld } from "../seen-world.ts";
import type { Textures } from "../textures.ts";
import { keyOf, type Position, plus } from "../world.ts";
import { FaceBuilder, type Faces, showsFace } from "./faces.ts";
import { cellsAlong } from "./ray.ts";
import { PICTURE } from "./sheet-picture.ts";

const SECTION = 16;
const REACH = 512;

type Section = {
  readonly origin: Position;
  readonly cells: Map<string, Position>;
  readonly mesh: Mesh<BufferGeometry, ShaderMaterial[]>;
};

const vertexShader = /* glsl */ `
  attribute vec3 tile;
  attribute vec3 color;
  flat varying vec3 vTile;
  varying vec3 vColor;
  varying vec2 vAt;

  void main() {
    vTile = tile;
    vColor = color;
    vAt = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const blockShader = /* glsl */ `
  flat varying vec3 vTile;
  varying vec3 vColor;
  varying vec2 vAt;

  ${PICTURE}

  void main() {
    gl_FragColor = vec4(picture(vTile, vAt).rgb * vColor, 1.0);
  }
`;

// See through, so that a wall nobody has looked at never hides what was seen.
const unseenShader = /* glsl */ `
  varying vec3 vColor;

  void main() {
    gl_FragColor = vec4(vColor, 0.65);
  }
`;

/**
 * The blocks on the map as spectator mode draws them. Like the game, it keeps
 * one mesh for each section of 16 blocks, and makes it again when a block in or
 * beside that section changes.
 */
export class BlockFaces {
  readonly object = new Group();

  private readonly seen: SeenWorld;
  private readonly builder: FaceBuilder;
  private readonly materials: ShaderMaterial[];
  private readonly sections = new Map<string, Section>();
  private readonly outdated = new Set<Section>();

  constructor(seen: SeenWorld, textures: Textures, sheet: Texture) {
    this.seen = seen;
    this.builder = new FaceBuilder(seen, textures);
    this.materials = [
      new ShaderMaterial({
        uniforms: { sheet: { value: sheet } },
        vertexShader,
        fragmentShader: blockShader,
      }),
      new ShaderMaterial({
        vertexShader,
        fragmentShader: unseenShader,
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
      mesh.geometry.dispose();
      mesh.geometry = geometryOf(this.builder.facesOf(cells.values(), origin));
    }
    this.outdated.clear();
  }

  /** The block whose face a ray from the eye meets first. */
  blockAt(eye: Vector3, toward: Vector3): Position | undefined {
    let last: string | null | undefined;
    for (const cell of cellsAlong(eye, toward, REACH)) {
      const block = this.seen.blockAt(cell);
      if (showsFace(block, last)) return cell;
      last = block;
    }
  }

  private sectionAround(position: Position): Section {
    const origin = originOf(position);
    const key = keyOf(origin);
    const known = this.sections.get(key);
    if (known) return known;

    const mesh = new Mesh(new BufferGeometry(), this.materials);
    mesh.position.set(origin.x, origin.y, origin.z);
    this.object.add(mesh);
    const section = { origin, cells: new Map(), mesh };
    this.sections.set(key, section);
    return section;
  }
}

function originOf({ x, y, z }: Position): Position {
  const floor = (n: number) => Math.floor(n / SECTION) * SECTION;
  return { x: floor(x), y: floor(y), z: floor(z) };
}

function geometryOf({ position, uv, tile, color, blocks, unseen }: Faces) {
  const geometry = new BufferGeometry();
  geometry.setAttribute("position", new Float32BufferAttribute(position, 3));
  geometry.setAttribute("uv", new Float32BufferAttribute(uv, 2));
  geometry.setAttribute("tile", new Float32BufferAttribute(tile, 3));
  geometry.setAttribute("color", new Float32BufferAttribute(color, 3));
  geometry.setIndex([...blocks, ...unseen]);
  geometry.addGroup(0, blocks.length, 0);
  geometry.addGroup(blocks.length, unseen.length, 1);
  const middle = SECTION / 2;
  geometry.boundingSphere = new Sphere(
    new Vector3(middle, middle, middle),
    SECTION,
  );
  return geometry;
}
