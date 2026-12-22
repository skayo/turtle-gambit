import type { Pack } from "./pack.ts";

/**
 * The blocks that the game shows nothing of, by the code of the game or of their
 * mod, or by a model that is empty on purpose. A block whose model is only
 * missing here isn't one, and shows as a plain cube.
 */
const INVISIBLE = [
  "minecraft:barrier",
  "minecraft:light",
  "minecraft:moving_piston",
  "minecraft:structure_void",
  "astralsorcery:flare_light",
  "create:crushing_wheel_controller",
  "create:fake_track",
  "create:water_wheel_structure",
  "immersiveengineering:fake_light",
  "integrateddynamics:invisible_light",
  "mekanism:advanced_bounding_block",
  "mekanism:bounding_block",
  "naturesaura:light",
  "occultism:lighted_air",
  "oritech:machine_core_hidden",
  "pneumaticcraft:drone_redstone_emitter",
  "pneumaticcraft:kerosene_lamp_light",
  "torchmaster:invisible_light",
];

/** Those of them that the pack has. */
export function invisibleIn(pack: Pack): string[] {
  return INVISIBLE.filter((block) => pack.blocks.has(block));
}
