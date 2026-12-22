import { Deeds } from "./deeds.ts";
import type { Turtle, Update } from "./turtle.ts";

/** All that the control server has told about the turtles. */
export class Fleet {
  link: "loading" | "live" | "lost" = "loading";
  private readonly known = new Map<number, Turtle>();
  private readonly withoutPlace = new Set<number>();
  private readonly deeds = new Map<number, Deeds>();

  hear(update: Update): void {
    switch (update.kind) {
      case "start":
        this.link = "live";
        this.deeds.clear();
        break;
      case "loading":
      case "lost":
        this.link = update.kind;
        break;
      case "unplaced":
        this.withoutPlace.add(update.id);
        break;
      case "turtle":
        this.withoutPlace.delete(update.turtle.id);
        this.known.set(update.turtle.id, update.turtle);
        break;
      case "command":
        this.deedsOf(update.by).add(update.command);
    }
  }

  /** In the order of their IDs, so that each one keeps its place. */
  get turtles(): readonly Turtle[] {
    return [...this.known.values()].sort((a, b) => a.id - b.id);
  }

  /** The IDs of those that nobody has told yet where they are. */
  get unplaced(): readonly number[] {
    return [...this.withoutPlace].sort((a, b) => a - b);
  }

  turtle(id: number): Turtle | undefined {
    return this.known.get(id);
  }

  deedsOf(id: number): Deeds {
    const deeds = this.deeds.get(id) ?? new Deeds();
    this.deeds.set(id, deeds);
    return deeds;
  }
}
