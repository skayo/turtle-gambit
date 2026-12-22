import type { Turn } from "./shape.ts";
import type { Block } from "./world.ts";

/** A model, turned some way. The higher its weight, the more often it's picked. */
export type Choice = Turn & { model: number; weight?: number };

/** What a block's state has to be, where "|" stands between values that fit. */
export type When = { [property: string]: string | number | boolean | When[] };

/**
 * How a block's state picks its models. Either one variant fits the state, such
 * as "facing=north,half=top", or the block is every part whose condition holds,
 * such as a fence's post and each of its arms.
 */
export type Rules =
  | { variants: { state: string; choices: Choice[] }[] }
  | { parts: { when?: When; choices: Choice[] }[] };

/** The choices for each model that makes up a block in this state. */
export function choicesFor(rules: Rules, state: Block["state"]): Choice[][] {
  const ways = "parts" in rules ? rules.parts : rules.variants;
  const fitting =
    "parts" in rules
      ? rules.parts.filter(({ when }) => !when || holds(when, state))
      : rules.variants.filter((v) => fits(v.state, state)).slice(0, 1);
  // A block whose state isn't known is drawn in the first way it can be.
  const drawn = fitting.length > 0 ? fitting : ways.slice(0, 1);
  return drawn.map(({ choices }) => choices);
}

/** Picks by where the block is, so that it looks the same every time. */
export function pickAt(choices: readonly Choice[], chance: number): Choice {
  const weightOf = ({ weight }: Choice) => weight ?? 1;
  const total = choices.reduce((sum, choice) => sum + weightOf(choice), 0);
  let left = chance * total;
  const picked = choices.find((choice) => {
    left -= weightOf(choice);
    return left < 0;
  });
  return picked ?? (choices[0] as Choice);
}

function fits(variant: string, state: Block["state"]): boolean {
  return variant
    .split(",")
    .filter(Boolean)
    .every((property) => {
      const [name = "", value] = property.split("=");
      return String(state[name.trim()]) === value?.trim();
    });
}

export function holds(when: When, state: Block["state"]): boolean {
  return Object.entries(when).every(([name, value]) => {
    if (Array.isArray(value)) {
      const each = (one: When) => holds(one, state);
      return name === "OR" ? value.some(each) : value.every(each);
    }
    return String(value).split("|").includes(String(state[name]));
  });
}
