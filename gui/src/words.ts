import type { Control, Job, Totals, Turtle, Update } from "./turtle.ts";
import { movesBetween } from "./world.ts";

/** For a place where no turtle has looked. */
export const NOT_SEEN = "Not seen yet";

export type Status = {
  /** A word or two for the map, or nothing while the turtle works. */
  brief: string;
  full: string;
  isTrouble: boolean;
};

export function nameOf({ id }: Turtle): string {
  return `Turtle ${id}`;
}

/** What to say over the map from now on, if an update changes that. */
export function noticeOf(
  update: Update,
  now: Date,
): { words: string; isTrouble: boolean } | undefined {
  switch (update.kind) {
    case "start":
      return { words: "No turtle has connected yet", isTrouble: false };
    case "lost":
      return {
        words: "The control server isn't answering. Trying again...",
        isTrouble: true,
      };
    case "unplaced":
      return {
        words: `Tell turtle ${update.id} where it is: turtles position ${update.id} X Y Z FACING`,
        isTrouble: false,
      };
    case "turtle": {
      const { full, isTrouble } = statusOf(update.turtle, now);
      const words = isTrouble ? `${nameOf(update.turtle)}: ${full}` : "";
      return { words, isTrouble };
    }
  }
}

/** The most pressing thing about a turtle. */
export function statusOf(turtle: Turtle, now: Date): Status {
  const { online, lastSeen, stopped, parked, job } = turtle;
  const trouble = (brief: string, full = brief) => {
    return { brief, full, isTrouble: true };
  };
  const calm = (brief: string, full = brief) => {
    return { brief, full, isTrouble: false };
  };
  if (!online) {
    return trouble("Offline", `Offline since ${timeOf(lastSeen, now)}`);
  }
  if (job?.state === "failed") return trouble("Needs help");
  if (needsFuel(turtle)) return trouble("Needs fuel");
  const isBusy = job?.state === "running";
  if (stopped) {
    return calm("Stopped", isBusy ? `Stopped in ${job.script}` : "Stopped");
  }
  if (isBusy) return calm("", job.script);
  return calm("Idle", parked ? "Idle until you resume it" : "Idle");
}

const CONTROLS: Record<Control, string> = { stop: "Stop", resume: "Resume" };

export function labelOf(control: Control, turtle: Turtle): string {
  return `${CONTROLS[control]} ${nameOf(turtle)}`;
}

/** What the turtle does after that, if there's something to say. */
export function effectOf(control: Control, { job, parked }: Turtle): string {
  if (control === "stop") return "It waits until you resume it";
  if (job?.state === "running") return `It carries on with ${job.script}`;
  return parked ? "Goals give it jobs again" : "";
}

/** What to do once the control server hasn't done what a button asked for. */
export function failureOf(control: Control, { id }: Turtle): string {
  return `${CONTROLS[control]} failed. Run turtles ${control} ${id}`;
}

/** How a job ended, if it ended badly. */
export function endOf({ script, state, problem }: Job): string | undefined {
  if (state === "running") return undefined;
  const end = `${script} ${state === "failed" ? "failed" : "was cut off"}`;
  return problem ? `${end}: ${problem}` : end;
}

export function needsFuel({ position, home, fuel }: Turtle): boolean {
  return fuel === 0 || (home !== null && fuel < movesBetween(position, home));
}

export function fuelOf({ position, home, fuel }: Turtle): string {
  const moves = counted(fuel, "move");
  if (!home) return moves;
  const movesHome = movesBetween(position, home);
  if (movesHome === 0) return `${moves}, at home`;
  return `${moves}, ${movesHome.toLocaleString()} to get home`;
}

export function inWords({ moves, dug, placed }: Totals): string {
  const done = [
    moves > 0 && counted(moves, "move"),
    dug > 0 && `${counted(dug, "block")} dug`,
    placed > 0 && `${counted(placed, "block")} placed`,
  ].filter((words) => words !== false);
  return done.join(", ");
}

const CLOCK = new Intl.DateTimeFormat([], { timeStyle: "short" });

/** The time without AM or PM, which is short enough to stand before a line. */
export function clockOf(moment: Date): string {
  return CLOCK.formatToParts(moment)
    .filter(({ type }) => type !== "dayPeriod")
    .map(({ value }) => value)
    .join("")
    .trim();
}

export function dayOf(moment: Date): string {
  return moment.toLocaleDateString([], { month: "short", day: "numeric" });
}

function counted(count: number, thing: string): string {
  return `${count.toLocaleString()} ${thing}${count === 1 ? "" : "s"}`;
}

function timeOf(moment: Date, now: Date): string {
  const isToday = moment.toDateString() === now.toDateString();
  return isToday
    ? moment.toLocaleTimeString([], { timeStyle: "short" })
    : dayOf(moment);
}
