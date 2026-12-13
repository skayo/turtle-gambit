import { type Frustum, Group, type Vector3 } from "three";
import type { LineSegments2 } from "three/examples/jsm/lines/LineSegments2.js";
import type { BlockShapes } from "../block-shapes.ts";
import { boundsOf } from "../region.ts";
import type { Quad } from "../shape.ts";
import type { WorkLeft } from "../work-left.ts";
import type { Block, Position } from "../world.ts";
import { BlockFaces } from "./block-faces.ts";
import { facesToDig } from "./faces-to-dig.ts";
import { type Pass, Sections } from "./sections.ts";
import type { SheetPictures } from "./sheet-picture.ts";
import {
  asPlanned,
  asToDig,
  outlineOf,
  TO_DIG,
  TO_PLACE,
} from "./work-looks.ts";

/** What's drawn of one job or goal, as far as there is something of it. */
type Drawn = {
  object: Group;
  toDig: { faces: Sections; look: Pass } | undefined;
  planned: BlockFaces | undefined;
  outlines: readonly LineSegments2[];
};

/** A block that a turtle is going to place, under the pointer. */
export type PlannedBlock = {
  position: Position;
  block: Block;
  /** All its faces, hidden ones too. */
  whole: readonly Quad[];
};

/**
 * The work ahead, over the map. The places that are left to dig are tinted, and
 * the blocks that are left to place are there already, but see through. A line
 * goes around the bounds of it all, and that's all there is of what comes later.
 */
export class ShownWork {
  readonly object = new Group();

  private readonly shapes: BlockShapes;
  private readonly asPlanned: readonly Pass[];
  private readonly drawn = new Map<WorkLeft, Drawn>();

  constructor(shapes: BlockShapes, pictures: SheetPictures) {
    this.shapes = shapes;
    this.asPlanned = asPlanned(pictures);
  }

  show(all: readonly WorkLeft[]): void {
    const staying = new Set(all);
    for (const work of this.drawn.keys()) {
      if (!staying.has(work)) this.remove(work);
    }
    for (const work of all) {
      if (!this.drawn.has(work)) this.add(work);
    }
  }

  changed(position: Position): void {
    for (const [work, { toDig, planned }] of this.drawn) {
      toDig?.faces.changed(position);
      if (work.plans(position)) planned?.changed(position);
    }
  }

  /** Draws again what changed since the last time. */
  refresh(): void {
    for (const { toDig, planned } of this.drawn.values()) {
      toDig?.faces.refresh();
      planned?.refresh();
    }
  }

  /** The animations on the planned blocks in view. */
  movingIn(view: Frustum): readonly number[] {
    return [...this.drawn.values()].flatMap(({ planned }) => [
      ...(planned?.movingIn(view) ?? []),
    ]);
  }

  /** The planned block that shows first in some direction. */
  pointedAt(eye: Vector3, toward: Vector3): PlannedBlock | undefined {
    const met = [...this.drawn].flatMap(([work, { planned }]) => {
      const position = planned?.pointedAt(eye, toward);
      const block = position && work.blockFor(position);
      if (!planned || !block) return [];
      return [{ position, block, whole: planned.wholeAt(position) }];
    });
    const distanceTo = ({ position }: PlannedBlock) =>
      eye.distanceToSquared(position);
    return met.sort((a, b) => distanceTo(a) - distanceTo(b))[0];
  }

  private add(work: WorkLeft): void {
    const { stage, areas, sites, blocks } = work.preview;
    const toDig = toDigIn(work);
    const planned = blocks.length > 0 ? this.plannedIn(work) : undefined;
    const outlines = [
      ...(areas.length > 0 ? [outlineOf(areas, TO_DIG, stage)] : []),
      ...(sites.length > 0 ? [outlineOf(sites, TO_PLACE, stage)] : []),
    ];

    const object = new Group();
    object.add(...outlines);
    if (toDig) object.add(toDig.faces.object);
    if (planned) object.add(planned.object);
    this.object.add(object);
    this.drawn.set(work, { object, toDig, planned, outlines });
  }

  private plannedIn(work: WorkLeft): BlockFaces {
    const blockAt = (position: Position) => work.blockFor(position);
    const faces = new BlockFaces({ blockAt }, this.shapes, this.asPlanned);
    for (const { position } of work.preview.blocks) faces.changed(position);
    return faces;
  }

  private remove(work: WorkLeft): void {
    const drawn = this.drawn.get(work);
    if (!drawn) return;
    this.drawn.delete(work);
    this.object.remove(drawn.object);
    drawn.toDig?.faces.dispose();
    for (const material of drawn.toDig?.look.materials ?? []) {
      material.dispose();
    }
    drawn.planned?.dispose();
    for (const { geometry, material } of drawn.outlines) {
      geometry.dispose();
      material.dispose();
    }
  }
}

function toDigIn(work: WorkLeft): Drawn["toDig"] {
  const { digs } = work.preview;
  const bounds = boundsOf(digs);
  if (!bounds) return undefined;
  const look = asToDig(bounds);
  const faces = new Sections((origin) => facesToDig(work, origin), [look]);
  for (const region of digs) faces.cover(region);
  return { faces, look };
}
