import type { Block, Facing, Position } from "./world.ts";

export type Stack = { name: string; count: number };

export type Turtle = {
  id: number;
  position: Position;
  facing: Facing;
  home: Position | null;
  /** How many moves the turtle can make before it must refuel. */
  fuel: number;
  online: boolean;
  lastSeen: Date;
  stopped: boolean;
  job: string | null;
  slots: readonly (Stack | null)[];
  selectedSlot: number;
  isAdvanced: boolean;
  /** The item ID of what it carries on each side, such as a pickaxe. */
  upgrades: { left: string | null; right: string | null };
};

/** A command, with what the turtle's function returned or why there is nothing. */
export type Command = {
  id: number;
  action: string;
  arguments: readonly unknown[];
  returned: readonly unknown[] | null;
  failure: string | null;
};

export type Update =
  | { kind: "turtle"; turtle: Turtle }
  | { kind: "command"; command: Command }
  | { kind: "block"; position: Position; block: Block | null };
