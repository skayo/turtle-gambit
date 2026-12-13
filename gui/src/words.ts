import type { Totals, Turtle, Update } from "./turtle.ts";
import { movesBetween } from "./world.ts";

/** What to say over the map from now on, if an update changes that. */
export function noticeOf(update: Update): string | undefined {
  switch (update.kind) {
    case "start":
      return "No turtle has connected yet";
    case "lost":
      return "The control server isn't answering. Trying again...";
    case "unplaced":
      return `Tell turtle ${update.id} where it is: turtles position ${update.id} X Y Z FACING`;
    case "turtle":
      return "";
  }
}

export function statusOf(
  { online, lastSeen, stopped, job }: Turtle,
  now: Date,
): string {
  if (!online) return `Offline since ${timeOf(lastSeen, now)}`;
  if (job?.state === "failed") return `${job.script} failed`;
  if (stopped) return "Stopped";
  return job?.script ?? "Idle";
}

export function canGetHome({ position, home, fuel }: Turtle): boolean {
  return !home || fuel >= movesBetween(position, home);
}

export function fuelOf({ position, home, fuel }: Turtle): string {
  const moves = counted(fuel, "move");
  if (!home) return moves;
  const movesHome = movesBetween(position, home);
  return `${moves}, ${movesHome.toLocaleString()} to get home`;
}

export function inWords({ moves, dug, placed }: Totals): string {
  const done = [
    moves > 0 && counted(moves, "move"),
    dug > 0 && `${counted(dug, "block")} dug`,
    placed > 0 && `${counted(placed, "block")} placed`,
  ].filter((words) => words !== false);
  return done.join(", ") || "nothing yet";
}

function counted(count: number, thing: string): string {
  return `${count.toLocaleString()} ${thing}${count === 1 ? "" : "s"}`;
}

function timeOf(moment: Date, now: Date): string {
  const isToday = moment.toDateString() === now.toDateString();
  return moment.toLocaleString([], {
    dateStyle: isToday ? undefined : "medium",
    timeStyle: "short",
  });
}
