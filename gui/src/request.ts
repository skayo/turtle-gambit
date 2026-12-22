import type { Position } from "./world.ts";

/** What somebody asked for at a place, for an agent to read. */
export type Request = {
  id: number;
  position: Position;
  /** The block that was there, or null where no turtle had looked. */
  block: string | null;
  text: string;
  /** Whether an agent has read it. */
  heard: boolean;
};

/** Passes one on, or throws if it didn't get to the control server. */
export type SendRequest = (position: Position, text: string) => Promise<void>;
