import type { Turtle } from "./turtle.ts";

/** "minecraft:deepslate_iron_ore" is "Deepslate Iron Ore". */
export function nameOf(id: string): string {
  return id
    .slice(id.indexOf(":") + 1)
    .split(/[_/]/)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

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
