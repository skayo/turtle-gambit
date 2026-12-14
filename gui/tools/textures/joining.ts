import type { Json, Pack } from "./pack.ts";

// Refined Storage's blocks join up into one network, and these mods add to it.
const NETWORK =
  /^(refinedstorage(_mekanism_integration)?|cabletiers|extrastorage|refinedtypes|stepcrafter):|^advancedperipherals:rs_bridge$/;
const NOT_IN_IT = /:(machine_casing|(creative_)?portable_grid)$/;
const CABLE = "refinedstorage:block/cable";
const AXES = [
  ["up", "down"],
  ["north", "south"],
  ["east", "west"],
];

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

/**
 * Gives Create's pipe the parts that the mod adds in code, by the sides that its
 * state names: an arm toward each, and a casing where three meet in one plane.
 */
export function joinPipes(pack: Pack): void {
  const part = (openTo: Json, name: string) => ({
    when: openTo,
    apply: { model: `create:block/fluid_pipe/${name}` },
  });
  const openToAll = (sides: readonly string[]) =>
    Object.fromEntries(sides.map((side) => [side, "true"]));
  const sides = AXES.flat();
  const junctions = AXES.flatMap((axis) => {
    const plane = sides.filter((side) => !axis.includes(side));
    return plane.map((closed) => openToAll(plane.filter((s) => s !== closed)));
  });
  pack.blocks
    .get("create:fluid_pipe")
    ?.multipart.push(
      ...sides.map((side) => part(openToAll([side]), `connection/${side}`)),
      part({ OR: junctions }, "casing"),
    );
}
