import type { Choice, Rules } from "../../src/block-rules.ts";
import type { Block } from "../../src/world.ts";
import { type Json, withNamespace } from "./pack.ts";

/**
 * How a block's state picks its models, with each model as a number into a list
 * of their names. Blocks of one kind, such as stairs, then share their rules.
 */
export function rulesOf(blockstate: Json): { rules: Rules; models: string[] } {
  const models: string[] = [];
  const choices = (apply: Json): Choice[] =>
    [apply]
      .flat()
      .filter((choice) => choice?.model)
      .map(({ model, x, y, uvlock, weight }) => {
        const name = withNamespace(model);
        if (!models.includes(name)) models.push(name);
        const choice: Choice = { model: models.indexOf(name) };
        if (x) choice.x = quarters(x);
        if (y) choice.y = quarters(y);
        if (uvlock) choice.keepsPictureUpright = true;
        if (weight > 1) choice.weight = weight;
        return choice;
      });

  const rules: Rules = blockstate?.multipart
    ? {
        parts: blockstate.multipart.map(({ when, apply }: Json) => ({
          when,
          choices: choices(apply),
        })),
      }
    : {
        variants: Object.entries(blockstate?.variants ?? {}).map(
          ([state, apply]) => ({ state, choices: choices(apply) }),
        ),
      };
  return { rules, models };
}

// Which value a property has in a block that nothing has happened to, if it can
// have one of these. No file says so.
const USUAL = ["false", "up", "north", "y", "none", "inactive", "up_down"];

/**
 * The state of a block that somebody just placed, as far as its rules go by it.
 * Those that it's given stay as they are.
 */
export function usualStateOf(
  blockstate: Json,
  given: Block["state"] = {},
): Block["state"] {
  const usual = [...valuesIn(blockstate)].map(([property, values]) => {
    const first = [...values].sort((a, b) => Number(a) - Number(b))[0] ?? "";
    return [property, USUAL.find((value) => values.has(value)) ?? first];
  });
  return { ...Object.fromEntries(usual), ...given };
}

/** Every value of each property that a block's rules go by. */
export function valuesIn(blockstate: Json): Map<string, Set<string>> {
  const found = new Map<string, Set<string>>();
  const add = (property: string, values: readonly string[]) => {
    const known = found.get(property) ?? [];
    found.set(property, new Set([...known, ...values]));
  };
  const addAll = (when: Json) => {
    for (const [property, value] of Object.entries(when ?? {})) {
      if (Array.isArray(value)) value.forEach(addAll);
      else add(property, String(value).split("|"));
    }
  };
  for (const { when } of blockstate?.multipart ?? []) addAll(when);
  for (const state of Object.keys(blockstate?.variants ?? {})) {
    for (const [, property = "", value = ""] of state.matchAll(
      /([^,=\s]+)=([^,\s]+)/g,
    )) {
      add(property, [value]);
    }
  }
  return found;
}

function quarters(degrees: number): number {
  return (((degrees / 90) % 4) + 4) % 4;
}
