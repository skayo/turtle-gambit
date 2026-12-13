import type { Turtle } from "./turtle.ts";

export function statusOf(
  { online, lastSeen, stopped, job }: Turtle,
  now: Date,
): string {
  if (!online) return `Offline since ${timeOf(lastSeen, now)}`;
  if (stopped) return "Stopped";
  return job ?? "Idle";
}

function timeOf(moment: Date, now: Date): string {
  const isToday = moment.toDateString() === now.toDateString();
  return moment.toLocaleString([], {
    dateStyle: isToday ? undefined : "medium",
    timeStyle: "short",
  });
}
