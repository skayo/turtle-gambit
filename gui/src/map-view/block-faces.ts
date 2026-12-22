import {
  DoubleSide,
  type Frustum,
  type Group,
  type IUniform,
  ShaderMaterial,
  type Vector3,
} from "three";
import type { BlockShapes } from "../block-shapes.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import { CLEAR, type Quad } from "../shape.ts";
import { keyOf, type Position } from "../world.ts";
import { ORDER } from "./draw-order.ts";
import { FaceBuilder, type Shown } from "./faces.ts";
import { HAZE, HAZE_OVER } from "./haze.ts";
import { placeOf } from "./light-sections.ts";
import { LIGHTING, LIT, SUNLIT } from "./lighting.ts";
import { MIRRORED, MIRRORING } from "./mirror.ts";
import { cellsAlong, distanceAlong } from "./ray.ts";
import { RIPPLES } from "./ripples.ts";
import { originOf, type Pass, SECTION, Sections } from "./sections.ts";
import { type Light, SeenLight } from "./seen-light.ts";
import { PICTURE, type SheetPictures } from "./sheet-picture.ts";
import { GLOWS } from "./soft-glow.ts";
import { SUN_AT, THROWS_SHADOW } from "./sun-shadows.ts";
import { isInSea, SEA_SURFACE, UNDER_WATER } from "./water.ts";

// A face's light depends on the place in front of it, and on what's over that.
const AROUND = 2;
const ACROSS = SECTION + 2 * AROUND;
const REACH = 512;

export const vertexShader = /* glsl */ `
  attribute vec4 tile;
  attribute vec3 color;
  attribute vec3 light;
  attribute vec3 facing;
  flat varying vec4 vTile;
  varying vec3 vColor;
  varying vec3 vLight;
  varying float vHaze;
  varying float vSunk;
  varying vec4 vWater;
  varying vec3 vPlace;
  flat varying vec3 vFacing;
  // Read inside the face, or the edge of a chest shows what's beside its piece.
  centroid varying vec2 vAt;

  ${HAZE_OVER}
  ${UNDER_WATER}

  void main() {
    vTile = tile;
    vColor = color;
    vLight = light;
    vPlace = (modelMatrix * vec4(position, 1.0)).xyz;
    vWater = waterOver(light, isInWater ? 0.0 : cameraPosition.y - vPlace.y);
    vFacing = facing;
    vHaze = hazeOver(vPlace - cameraPosition);
    vSunk = sunkIn(vPlace - cameraPosition);
    vAt = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const shaderStart = /* glsl */ `
  flat varying vec4 vTile;
  varying vec3 vColor;
  varying vec3 vLight;
  varying float vHaze;
  varying float vSunk;
  varying vec4 vWater;
  varying vec3 vPlace;
  flat varying vec3 vFacing;
  centroid varying vec2 vAt;
  uniform vec3 hazeColor;

  ${PICTURE}
  ${LIT}
  ${SUN_AT}
  ${RIPPLES}
  ${SUNLIT}
  ${UNDER_WATER}

  vec3 shownIn(vec3 color) {
    vec3 inLight = sunlit(color, vLight, vPlace, vFacing);
    return mix(underWater(inLight, vWater), hazeColor, vHaze);
  }
`;

const solidShader = /* glsl */ `
  ${shaderStart}

  // What sinks into the sea loses pixels evenly, since blending would cost far
  // more, and for every block.
  float grain() {
    float at = dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715));
    return fract(52.9829189 * fract(at)) * 0.999 + 0.0005;
  }

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (shown.a < 0.5 || vSunk > grain()) discard;
    gl_FragColor = vec4(shownIn(shown.rgb * vColor), 1.0);
  }
`;

const clearShader = /* glsl */ `
  ${shaderStart}

  ${MIRRORING}

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (isSea(vPlace, vFacing)) {
      vec4 water = mirroring(shown.a, vLight, vPlace);
      gl_FragColor = vec4(mix(water.rgb, hazeColor, vHaze), water.a);
      return;
    }
    gl_FragColor = vec4(shownIn(shown.rgb * vColor), shown.a * (1.0 - vSunk));
  }
`;

const seaEndVertexShader = /* glsl */ `
  uniform bool isInWater;

  void main() {
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    bool isOverSea = cameraPosition.y > ${SEA_SURFACE.toFixed(4)} && !isInWater;
    if (!isOverSea) gl_Position = vec4(2.0, 2.0, 2.0, 1.0); // out of the picture
  }
`;

const shadowVertexShader = /* glsl */ `
  attribute vec4 tile;
  flat varying vec4 vTile;
  varying vec2 vAt;

  void main() {
    vTile = tile;
    vAt = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const shadowShader = /* glsl */ `
  flat varying vec4 vTile;
  varying vec2 vAt;

  ${PICTURE}

  void main() {
    if (picture(vTile, vAt).a < 0.5) discard;
    gl_FragColor = vec4(1.0);
  }
`;

const glowVertexShader = /* glsl */ `
  attribute vec4 tile;
  attribute float glow;
  flat varying vec4 vTile;
  flat varying float vGlow;
  varying float vHaze;
  varying vec2 vAt;

  ${HAZE_OVER}

  void main() {
    vTile = tile;
    vGlow = glow;
    vAt = uv;
    vHaze = hazeOver((modelMatrix * vec4(position, 1.0)).xyz - cameraPosition);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

const glowShader = /* glsl */ `
  flat varying vec4 vTile;
  flat varying float vGlow;
  varying float vHaze;
  varying vec2 vAt;

  ${PICTURE}

  void main() {
    vec4 shown = picture(vTile, vAt);
    if (shown.a < 0.5) discard;
    // A lantern's flame glows, and not the iron around it. A flame that's nearly
    // white would make a glow without a color.
    float bright = max(shown.r, max(shown.g, shown.b));
    vec3 color = shown.rgb * shown.rgb * bright;
    gl_FragColor = vec4(color * vGlow * (1.0 - vHaze), 1.0);
  }
`;

/** What's seen in a section and just around it, looked up once for each place. */
class SightsAround {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly origin: Position;
  private readonly sights = new Array<Sight>(ACROSS ** 3);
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
 * How the blocks look that turtles have seen. `outdoors` holds the uniforms of
 * SunShadows, Mirror, and Ripples.
 */
export function asSeen(
  { uniforms }: SheetPictures,
  outdoors: Record<string, IUniform>,
): Pass {
  const picture = {
    uniforms: { ...uniforms, ...LIGHTING, ...HAZE, ...outdoors },
    vertexShader,
  };
  const solid = new ShaderMaterial({ ...picture, fragmentShader: solidShader });
  const clear = new ShaderMaterial({
    ...picture,
    fragmentShader: clearShader,
    transparent: true,
    depthWrite: false,
  });
  return {
    materials: [solid, clear],
    order: ORDER.clearBlocks,
    isLit: true,
    layers: [0, MIRRORED],
  };
}

/** What throws a shadow in the sun, for a camera on that layer. */
export function asShadow({ uniforms }: SheetPictures): Pass {
  const thrown = new ShaderMaterial({
    uniforms,
    vertexShader: shadowVertexShader,
    fragmentShader: shadowShader,
    side: DoubleSide, // a wall may show only its side away from the sun
    colorWrite: false,
  });
  const none = new ShaderMaterial({ visible: false });
  return {
    materials: [thrown, none],
    order: 0,
    layers: [THROWS_SHADOW],
    isOnlyOutdoors: true,
  };
}

/**
 * Where the sea ends that turtles have seen, for an eye over it. It draws nothing
 * and only hides what's behind it, so that the open sea shows there, and not the
 * sea floor from the side.
 */
export function asSeaEnd(): Pass {
  const none = new ShaderMaterial({ visible: false });
  const hiding = new ShaderMaterial({
    uniforms: HAZE,
    vertexShader: seaEndVertexShader,
    colorWrite: false,
    // The water right under the surface has a side of its own in the same place.
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -4,
  });
  return {
    materials: [none, none, hiding],
    order: ORDER.seaEnd,
    isOnlySeaEnd: true,
  };
}

/** Only what gives light, with all else black, for a camera on that layer. */
export function asGlow({ uniforms }: SheetPictures): Pass {
  const glowing = new ShaderMaterial({
    uniforms: { ...uniforms, ...HAZE },
    vertexShader: glowVertexShader,
    fragmentShader: glowShader,
  });
  const none = new ShaderMaterial({ visible: false });
  return { materials: [glowing, none], order: 0, layers: [GLOWS] };
}

/** The blocks on the map as spectator mode draws them. */
export class BlockFaces {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly shapes: BlockShapes;
  private readonly sections: Sections;
  /** Only if a pass shows it. */
  private readonly light: SeenLight | undefined;
  /** The places to draw in each section. */
  private readonly cells = new Map<string, Map<number, Position>>();
  /** The faces in each section. */
  private readonly shown = new Map<string, readonly Shown[]>();

  constructor(
    seen: Pick<SeenWorld, "blockAt">,
    shapes: BlockShapes,
    passes: readonly Pass[],
  ) {
    this.seen = seen;
    this.shapes = shapes;
    const isLit = passes.some((pass) => pass.isLit);
    this.light = isLit ? new SeenLight(seen, shapes) : undefined;
    this.sections = new Sections(
      (origin) => {
        const builder = this.builderAt(origin);
        const cells = this.cells.get(keyOf(origin))?.values() ?? [];
        const shown = builder.shownOf(cells);
        if (this.light) this.shown.set(keyOf(origin), shown);
        return builder.meshOf(shown, origin);
      },
      passes,
      (origin) => {
        const shown = this.shown.get(keyOf(origin)) ?? [];
        return this.builderAt(origin).lightOf(shown);
      },
    );
  }

  get object(): Group {
    return this.sections.object;
  }

  /** How often something has changed so far that may throw a shadow in the sun. */
  get changesOutdoors(): number {
    return this.sections.changesOutdoors;
  }

  changed(position: Position): void {
    const section = keyOf(originOf(position));
    const cells = this.cells.get(section) ?? new Map<number, Position>();
    this.cells.set(section, cells.set(placeOf(position), position));
    this.sections.cover({ low: position, high: position });
    this.sections.changed(position);
    this.light?.changed(position);
  }

  /** The light in a place, once `refresh` has brought it up to date. */
  lightAt(position: Position): Light {
    return this.light?.at(position) ?? { lamps: 0, sky: 15, water: 0 };
  }

  /** Whether some meshes that changed are left for the next time. */
  get isBehind(): boolean {
    return this.sections.isBehind;
  }

  /**
   * Makes the meshes again that changed since the last time. For an eye, it puts
   * what's see through in order, and leaves some for the next time if there are
   * many.
   */
  refresh(eye?: Vector3): void {
    for (const region of this.light?.settle() ?? []) {
      this.sections.lightChanged(region);
    }
    this.sections.refresh(eye);
  }

  /** Whether any block in view may give light. */
  hasGlowIn(view: Frustum): boolean {
    return this.sections.hasGlowIn(view);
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

  private builderAt(origin: Position): FaceBuilder {
    const light = this.light?.around(origin);
    const sights = light ?? new SightsAround(this.seen, origin);
    return new FaceBuilder(sights, this.shapes, light, (water) =>
      isInSea(water, this.seen, this.shapes),
    );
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
