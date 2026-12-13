import type { Choice, Rules } from "../../src/block-rules.ts";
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

function quarters(degrees: number): number {
  return (((degrees / 90) % 4) + 4) % 4;
}
