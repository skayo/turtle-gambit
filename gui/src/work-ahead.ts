import type { SeenWorld } from "./seen-world.ts";
import { type Preview, WorkLeft } from "./work-left.ts";
import type { Position } from "./world.ts";

/** Everything that the control server has told about the work ahead. */
export class WorkAhead {
  all: readonly WorkLeft[] = [];
  private readonly seen: SeenWorld;

  constructor(seen: SeenWorld) {
    this.seen = seen;
  }

  /** For when the control server tells everything anew. It may have restarted and count its previews from 1 again. */
  forget(): void {
    this.all = [];
  }

  hear(previews: readonly Preview[]): void {
    const known = new Map(this.all.map((work) => [work.preview.id, work]));
    this.all = previews.map(
      (preview) => known.get(preview.id) ?? new WorkLeft(preview, this.seen),
    );
  }

  blockChanged(position: Position): void {
    for (const work of this.all) work.changed(position);
  }

  /** How much of a turtle's job is done, from 0 to 1, if that can be told. */
  shareDoneBy(turtle: number): number | undefined {
    const job = this.all.find(
      ({ preview }) =>
        preview.stage === "under way" && preview.turtle === turtle,
    );
    return job?.shareDone;
  }

  /** What somebody only asked to see. */
  get notStarted(): readonly Preview[] {
    const previews = this.all.map(({ preview }) => preview);
    return previews.filter(({ stage }) => stage === "not started");
  }
}
