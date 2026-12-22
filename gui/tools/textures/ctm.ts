import type { Joins } from "../../src/seamless.ts";
import { type Json, type Pack, withNamespace } from "./pack.ts";
import { picturesBeside, picturesIn, type Seamless } from "./seamless.ts";

/**
 * How a picture joins up by the notes of the mod CTM beside its file. They name a
 * second file with the rest of its pictures, or another picture to go by.
 */
export function seamlessInCtm(
  pack: Pack,
  texture: string,
  { type = "", textures = [], proxy, extra = {} }: Json,
): Seamless | undefined {
  if (proxy) {
    const other = withNamespace(proxy);
    const notes = pack.textureNotes.get(other)?.ctm;
    if (!notes || !pack.hasTexture(other)) return undefined;
    return seamlessInCtm(pack, other, { ...notes, proxy: undefined });
  }
  const { connect_to: others, connect_inside: evenCovered } = extra;
  const some = others && {
    any: [others].flat().map(({ block }: Json) => ({ block })),
  };
  const same = extra.ignore_states ? { same: [] } : "same state";
  const base: Joins = some ?? same;
  const joins = evenCovered ? base : { uncovered: base };
  if (type === "ctm:optifine_full") {
    const pictures = picturesIn(texture, "optifine");
    return { alone: pictures[0] ?? texture, pictures, joins };
  }
  const [joined] = textures.map(withNamespace);
  if (type.toLowerCase() !== "ctm" || !pack.hasTexture(joined)) return;
  return { alone: texture, pictures: picturesBeside(texture, joined), joins };
}
