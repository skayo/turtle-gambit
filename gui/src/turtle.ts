import type { Answer } from "./answer.ts";
import type { News } from "./news.ts";
import type { Request } from "./request.ts";
import type { Preview } from "./work-left.ts";
import type { Block, Facing, Position } from "./world.ts";

export type Stack = { name: string; count: number };

/**
 * A script at work on a turtle, or the last one if it ended badly. One that was
 * cut off only lost its turtle, and one that failed needs a person. One that
 * waits was cut off too, and carries on once its turtle is back.
 */
export type Job = {
  script: string;
  /** What the script was started with, by the names of its parameters. */
  arguments: Readonly<Record<string, unknown>>;
  state: "running" | "waiting" | "failed" | "cut off";
  problem: string | null;
};

export type Totals = { moves: number; dug: number; placed: number };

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
  /** Whether goals give it no jobs until someone resumes it. */
  parked: boolean;
  job: Job | null;
  /** When its last job ended, unless it has one now or never had any. */
  idleSince: Date | null;
  slots: readonly (Stack | null)[];
  selectedSlot: number;
  isAdvanced: boolean;
  /** The item ID of what it carries on each side, such as a pickaxe. */
  upgrades: { left: string | null; right: string | null };
  totals: Totals;
};

/** What the page can do to a turtle, by the command line tool's names for it. */
export type Control = "stop" | "resume";

/** A command, with what the turtle's function returned or why there is nothing. */
export type Command = {
  id: number;
  sent: Date;
  action: string;
  arguments: readonly unknown[];
  returned: readonly unknown[] | null;
  failure: string | null;
};

export type Update =
  /** The control server is there, and all that it knows is on its way. */
  | { kind: "loading" }
  /** All that's known follows, with the commands from before. */
  | { kind: "start" }
  | { kind: "lost" }
  /** A turtle that nobody has told yet where it is. */
  | { kind: "unplaced"; id: number }
  | { kind: "turtle"; turtle: Turtle }
  | { kind: "command"; by: number; command: Command }
  | { kind: "block"; position: Position; block: Block | null }
  /** What ended, with the earliest first. After a start, that's all of a day. */
  | { kind: "news"; news: readonly News[]; areNew: boolean }
  /** All the work ahead that there is to show, in place of what there was. */
  | { kind: "previews"; previews: readonly Preview[] }
  /** Every answer to the work that's shown, the earliest first. */
  | { kind: "answers"; answers: readonly Answer[] }
  /** Those that no agent has read, and the last that one has, the earliest first. */
  | { kind: "requests"; requests: readonly Request[] };
