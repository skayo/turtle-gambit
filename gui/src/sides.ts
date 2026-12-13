import { isPlain } from "./names.ts";
import type { Sight } from "./seen-world.ts";
import type { Turtle } from "./turtle.ts";
import { AHEAD, DOWN, type Position, turnedRight, UP } from "./world.ts";

/** What a turtle sees on one side, such as "Ahead". */
export type Side = { name: string; sight: Sight };

/** Which way each side of a turtle is, by its name. */
export function around({
  facing,
}: Pick<Turtle, "facing">): [string, Position][] {
  return [
    ["Above", UP],
    ["Ahead", AHEAD[facing]],
    ["Below", DOWN],
    ["Left", AHEAD[turnedRight(facing, 3)]],
    ["Right", AHEAD[turnedRight(facing, 1)]],
    ["Behind", AHEAD[turnedRight(facing, 2)]],
  ];
}

/** The blocks beside a turtle that aren't plain rock, each kind once. */
export function findsAmong(sides: readonly Side[]): string[] {
  const ids = sides.flatMap(({ sight }) => (sight ? [sight.name] : []));
  return [...new Set(ids)].filter((id) => !isPlain(id));
}
