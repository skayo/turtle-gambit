import type { InPot, PackIndex } from "../../src/pack-index.ts";
import type { Point } from "../../src/shape.ts";
import type { Block } from "../../src/world.ts";
import { usualStateOf, valuesIn } from "./blockstates.ts";
import { type Json, type Pack, withNamespace } from "./pack.ts";

/** The seeds that only code names, by the crop that grows from them. */
const SEEDS: Record<string, string> = {
  "minecraft:wheat": "minecraft:wheat_seeds",
  "minecraft:beetroots": "minecraft:beetroot_seeds",
  "minecraft:carrots": "minecraft:carrot",
  "minecraft:potatoes": "minecraft:potato",
  "minecraft:pumpkin_stem": "minecraft:pumpkin_seeds",
  "minecraft:melon_stem": "minecraft:melon_seeds",
  "minecraft:cocoa": "minecraft:cocoa_beans",
  "minecraft:cave_vines": "minecraft:glow_berries",
  "minecraft:sweet_berry_bush": "minecraft:sweet_berries",
  "actuallyadditions:coffee": "actuallyadditions:coffee_beans",
  "actuallyadditions:rice": "actuallyadditions:rice_seeds",
  "actuallyadditions:canola": "actuallyadditions:canola_seeds",
  "actuallyadditions:flax": "actuallyadditions:flax_seeds",
};
const HALVES = [
  ["lower", "upper"],
  ["bottom", "top"],
];
const QUARTERS_AROUND_X: Record<string, number> = {
  X_90: 3,
  X_180: 2,
  X_270: 1,
};

/**
 * What stands in a Botany Pot for each soil, and for each seed once it's grown.
 * The mod's recipes name a block for each, and leave the rest to its code.
 */
export function potsOf(pack: Pack): PackIndex["pots"] {
  const pots: {
    soils: Record<string, InPot>;
    plants: Record<string, InPot[]>;
  } = { soils: {}, plants: {} };
  for (const recipe of pack.potRecipes.values()) {
    const { type, block, input, render_options: options } = recipe;
    const shown = [recipe.display ?? []].flat();
    const shownAs = shown.flatMap((display) => displayed(pack, display));
    switch (type) {
      case "botanypots:soil":
        for (const item of itemsOf(input)) {
          if (shownAs[0]) pots.soils[item] = shownAs[0];
        }
        break;
      case "botanypots:block_derived_soil": {
        const [soil] = blockInPot(pack, block);
        if (soil) pots.soils[block] = { ...soil, onlyTop: true };
        break;
      }
      case "botanypots:crop":
        for (const seed of itemsOf(input)) pots.plants[seed] = shownAs;
        break;
      case "botanypots:block_derived_crop": {
        const plant = shown.length > 0 ? shownAs : grown(pack, block, options);
        const seeds = input ? itemsOf(input) : [SEEDS[block] ?? block];
        for (const seed of seeds) pots.plants[seed] = plant;
        break;
      }
      case "botanypotsmystical:mystical_crop": {
        const crop = recipe.crop_id.replace(/^\w+/, "mysticalagriculture");
        pots.plants[`${crop}_seeds`] = grown(pack, `${crop}_crop`);
      }
    }
  }
  // The recipes also name what other packs have.
  for (const [seed, plant] of Object.entries(pots.plants)) {
    if (plant.length === 0) delete pots.plants[seed];
  }
  return pots;
}

function displayed(pack: Pack, display: Json): InPot[] {
  const { type, block, block_state: shown, options, phases } = display;
  switch (type) {
    case "botanypots:simple":
      return blockInPot(pack, shown.block, shown.properties, options);
    case "botanypots:aging":
      return grown(pack, block, options);
    case "botanypots:transitional":
      return displayed(pack, phases.at(-1));
  }
  return [];
}

/** A plant in its last stage, or both halves of one that's two blocks high. */
function grown(pack: Pack, block: string, options?: Json): InPot[] {
  const values = valuesIn(pack.blocks.get(withNamespace(block)));
  const halves = HALVES.find(([low = ""]) => values.get("half")?.has(low));
  if (halves) {
    return halves.flatMap((half) => blockInPot(pack, block, { half }, options));
  }
  const stage = ["flower_amount", "age"].find((name) => values.has(name));
  if (!stage) return blockInPot(pack, block, {}, options);
  const last = Math.max(...[...(values.get(stage) ?? [])].map(Number));
  return blockInPot(pack, block, { [stage]: last }, options);
}

function blockInPot(
  pack: Pack,
  name: string,
  properties: Block["state"] = {},
  { scale, offset, rotation }: Json = {},
): InPot[] {
  const block = withNamespace(name);
  const blockstate = pack.blocks.get(block);
  if (!blockstate) return [];
  // Out of water, this one would look dead.
  const inWater = block === "minecraft:sea_pickle" && { waterlogged: "true" };
  const state = usualStateOf(blockstate, { ...properties, ...inWater });
  return [
    {
      block,
      state,
      ...(scale && { scale: scale as Point }),
      ...(offset && { lift: offset[1] }),
      ...(rotation && { x: QUARTERS_AROUND_X[rotation] ?? 0 }),
    },
  ];
}

function itemsOf(ingredient: Json): string[] {
  return [ingredient ?? []].flat().flatMap(({ item }) => item ?? []);
}
