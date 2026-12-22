import type { Block } from "./world.ts";

type State = Block["state"];

const COPPER_BULBS = { copper: 15, exposed: 12, weathered: 8, oxidized: 4 };

/** The light that each block gives, from 1 to 15, as the game's code has it. */
const GLOW: Readonly<Record<string, number>> = {
  "minecraft:amethyst_cluster": 5,
  "minecraft:beacon": 15,
  "minecraft:blast_furnace": 13,
  "minecraft:brewing_stand": 1,
  "minecraft:brown_mushroom": 1,
  "minecraft:calibrated_sculk_sensor": 1,
  "minecraft:campfire": 15,
  "minecraft:conduit": 15,
  "minecraft:crying_obsidian": 10,
  "minecraft:deepslate_redstone_ore": 9,
  "minecraft:dragon_egg": 1,
  "minecraft:enchanting_table": 7,
  "minecraft:end_gateway": 15,
  "minecraft:end_portal": 15,
  "minecraft:end_portal_frame": 1,
  "minecraft:end_rod": 14,
  "minecraft:ender_chest": 7,
  "minecraft:fire": 15,
  "minecraft:furnace": 13,
  "minecraft:glow_lichen": 7,
  "minecraft:glowstone": 15,
  "minecraft:jack_o_lantern": 15,
  "minecraft:lantern": 15,
  "minecraft:large_amethyst_bud": 4,
  "minecraft:lava": 15,
  "minecraft:lava_cauldron": 15,
  "minecraft:magma_block": 3,
  "minecraft:medium_amethyst_bud": 2,
  "minecraft:nether_portal": 11,
  "minecraft:ochre_froglight": 15,
  "minecraft:pearlescent_froglight": 15,
  "minecraft:redstone_lamp": 15,
  "minecraft:redstone_ore": 9,
  "minecraft:redstone_torch": 7,
  "minecraft:redstone_wall_torch": 7,
  "minecraft:sculk_catalyst": 6,
  "minecraft:sculk_sensor": 1,
  "minecraft:sea_lantern": 15,
  "minecraft:shroomlight": 15,
  "minecraft:small_amethyst_bud": 1,
  "minecraft:smoker": 13,
  "minecraft:soul_campfire": 10,
  "minecraft:soul_fire": 10,
  "minecraft:soul_lantern": 10,
  "minecraft:soul_torch": 10,
  "minecraft:soul_wall_torch": 10,
  "minecraft:torch": 14,
  "minecraft:verdant_froglight": 15,
  "minecraft:wall_torch": 14,
  "astralsorcery:flare_light": 15,
  "irons_spellbooks:deepslate_mithril_ore": 9,
  "rftoolsbase:dimensionalshard_overworld": 7,
};

/** The blocks that glow more or less by something else than being lit. */
const GLOW_BY_STATE: Readonly<Record<string, (state: State) => number>> = {
  "minecraft:cave_vines": ({ berries }) => (berries ? 14 : 0),
  "minecraft:cave_vines_plant": ({ berries }) => (berries ? 14 : 0),
  "minecraft:light": ({ level }) => Number(level ?? 15),
  "minecraft:respawn_anchor": ({ charges }) =>
    [0, 3, 7, 11, 15][Number(charges)] ?? 0,
  "minecraft:sea_pickle": ({ waterlogged, pickles }) =>
    waterlogged ? 3 + 3 * Number(pickles) : 0,
  "minecraft:trial_spawner": ({ trial_spawner_state: now }) =>
    ({ inactive: 0, cooldown: 0, waiting_for_players: 4 })[String(now)] ?? 8,
  "minecraft:vault": ({ vault_state: now }) => (now === "inactive" ? 6 : 12),
};

/** How much light a block gives, from 0 to 15. */
export function glowOf({ name, state }: Block): number {
  if (state.lit === false) return 0;
  const own = GLOW_BY_STATE[name]?.(state) ?? GLOW[name];
  if (own !== undefined) return own;

  if (typeof state.light_level === "number") return state.light_level;
  // A botany pot's level is the light of the plant in it.
  if (/botany_pot$/.test(name)) return Number(state.level ?? 0);
  if (/candle$/.test(name) && state.lit) return 3 * Number(state.candles ?? 1);
  if (/candle_cake$/.test(name) && state.lit) return 3;
  const bulb = /(copper|exposed|weathered|oxidized)(_copper)?_bulb$/.exec(name);
  if (bulb) return COPPER_BULBS[bulb[1] as keyof typeof COPPER_BULBS];
  return glowOfAKind(name);
}

/** A mod's lantern or torch glows like the game's own, whose code it shares. */
function glowOfAKind(name: string): number {
  const [kind] =
    /(?<![a-z])(soul_)?(wall_)?(torch|lantern|campfire)$/.exec(name) ?? [];
  if (!kind) return 0;
  return (
    GLOW[`minecraft:${kind}`] ??
    GLOW[`minecraft:${kind.replace("wall_", "")}`] ??
    0
  );
}
