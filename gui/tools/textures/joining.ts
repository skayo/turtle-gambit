import type { Pack } from "./pack.ts";

// Refined Storage's blocks join up into one network, and these mods add to it.
const NETWORK =
  /^(refinedstorage(_mekanism_integration)?|cabletiers|extrastorage|refinedtypes|stepcrafter):|^advancedperipherals:rs_bridge$/;
const NOT_IN_IT = /:(machine_casing|(creative_)?portable_grid)$/;
const CABLE = "refinedstorage:block/cable";

export function joinsUp(block: string): boolean {
  return NETWORK.test(block) && !NOT_IN_IT.test(block);
}

/**
 * Makes each cable its middle alone, and tells the model of the arm that it
 * reaches out with, by the model of the cable. The mod puts the two together in
 * code, by what is beside the cable.
 */
export function splitCables(pack: Pack): Map<string, string> {
  const arms = new Map<string, string>();
  for (const [id, { loader, color }] of pack.models) {
    if (loader !== "refinedstorage:cable") continue;
    pack.models.set(id, { parent: `${CABLE}/core/${color}` });
    arms.set(id, `${CABLE}/extension/${color}`);
  }
  return arms;
}
