import type { Joins } from "../../src/seamless.ts";
import { isNever, joinsFrom } from "./joins.ts";
import { type Json, type Pack, withModels, withNamespace } from "./pack.ts";
import {
  isLayout,
  picturesIn,
  picturesInRow,
  type Seamless,
} from "./seamless.ts";

/** How a picture of a model joins up by the notes of the mod Fusion beside it. */
export function seamlessInFusion(
  family: readonly Json[],
  texture: string,
  face: Json,
  notes: Json,
): Seamless | undefined {
  const joins = joinsInFusion(family, face, notes);
  const { layout = "full" } = notes;
  if (isNever(joins)) return undefined;
  if (layout !== "pieced" && !isLayout(layout)) return undefined;
  const pictures =
    layout === "pieced" ? picturesInRow(texture) : picturesIn(texture, layout);
  return { alone: pictures[0] ?? texture, pictures, joins };
}

/** Hides the edges between panes that stand on each other, where Fusion does. */
export function stackPanes(pack: Pack): void {
  for (const { pane_culling_fix: isWanted, targets = [] } of pack.fusionFixes) {
    if (!isWanted) continue;
    for (const target of targets) {
      const block = withNamespace(target.block ?? target);
      const blockstate = pack.blocks.get(block);
      if (!blockstate) continue;
      const stacked = withModels(blockstate, (model) => {
        const id = `${model}/stacked`;
        pack.models.set(id, { parent: model, stacks: true });
        return id;
      });
      pack.blocks.set(block, stacked);
    }
  }
}

/**
 * Which blocks a face joins, in the mod Fusion. A model says so for all of its
 * pictures, or for each by the name it has in the model. Names lead to others.
 */
function joinsInFusion(
  family: readonly Json[],
  face: Json,
  { connections: usual }: Json,
): Joins {
  const own = family.find(({ connections }) => connections)?.connections;
  const isForAll = Array.isArray(own) || typeof own?.type === "string";
  const rules = isForAll ? { default: own } : (own ?? {});
  const textures = Object.assign(
    {},
    ...family.map((model) => model.textures).toReversed(),
  );
  const seen = new Set<string>();
  for (let name = plainName(face.connections ?? face.texture); ; ) {
    const rule = rules[name];
    if (rule && typeof rule !== "string") return joinsFrom(rule);
    seen.add(name);
    const next = plainName(rule ?? textures[name] ?? "default");
    if (seen.has(next)) break;
    name = next;
  }
  return usual ? joinsFrom(usual) : "same state";
}

function plainName(name: Json): string {
  return String(name?.sprite ?? name).replace(/^#/, "");
}
