import { DIRECTIONS, type Direction } from "../../src/shape.ts";
import { rulesOf } from "./blockstates.ts";
import type { Json, Pack } from "./pack.ts";

const TIER = "(basic|advanced|elite|ultimate)";
/** The blocks of each network, which has its first block's name if it has none here. */
const NETWORKS: readonly { name?: string; blocks: RegExp; except?: RegExp }[] =
  [
    {
      // These mods add to Refined Storage's own blocks.
      name: "refinedstorage",
      blocks:
        /^(refinedstorage(_mekanism_integration)?|cabletiers|extrastorage|refinedtypes|stepcrafter):|^advancedperipherals:rs_bridge$/,
      except: /:(machine_casing|(creative_)?portable_grid)$/,
    },
    {
      name: "ae2",
      blocks:
        /^ae2:(cable_bus|controller|drive|chest|interface|io_port|pattern_provider|molecular_assembler|charger|inscriber|energy_acceptor|((dense|creative)_)?energy_cell|crafting_(unit|accelerator|monitor)|\d+k_crafting_storage|spatial_(pylon|io_port|anchor)|quantum_(ring|link)|wireless_access_point|growth_accelerator|vibration_chamber|crystal_resonance_generator)$|^advancedperipherals:me_bridge$/,
    },
    {
      name: "integrateddynamics",
      blocks:
        /^integrateddynamics:(cable|coal_generator|delay|energy_battery(_creative)?|logic_programmer|materializer|mechanical_\w+|proxy|variablestore)$/,
    },
    ...["universal_cable", "mechanical_pipe", "pressurized_tube"].map(
      (kind) => ({
        name: `mekanism:${kind}`,
        blocks: new RegExp(`^mekanism:${TIER}_${kind}$`),
      }),
    ),
    {
      name: "mekanism:thermodynamic_conductor",
      blocks: new RegExp(`^mekanism:${TIER}_thermodynamic_conductor$`),
    },
    {
      name: "mekanism:transporter",
      blocks: new RegExp(
        `^mekanism:(${TIER}_logistical|restrictive|diversion)_transporter$`,
      ),
    },
    {
      name: "pneumaticcraft",
      blocks: /^pneumaticcraft:((advanced|reinforced)_)?pressure_tube$/,
    },
    // Each of these joins no other kind.
    { blocks: /^moderndynamics:(\w+_)?(pipe|cable)$/ },
    { blocks: /^enderio:conduit$/ },
    { blocks: /^modern_industrialization:pipe$/ },
  ];

const CABLE = "refinedstorage:block/cable";
const AXES = [
  ["up", "down"],
  ["north", "south"],
  ["east", "west"],
];
/** How to turn what points north so that it points to a side instead. */
const FROM_NORTH: Record<Direction, Json> = {
  north: {},
  east: { y: 90 },
  south: { y: 180 },
  west: { y: 270 },
  up: { x: 270 },
  down: { x: 90 },
};

/** The name of the network that a block joins, if it joins one. */
export function networkOf(block: string): string | undefined {
  const network = NETWORKS.find(
    ({ blocks, except }) => blocks.test(block) && !except?.test(block),
  );
  return network && (network.name ?? block);
}

/** Whether a block's rules go by the sides where it joins others. */
export function hasArms(blockstate: Json): boolean {
  return JSON.stringify(blockstate).includes('"joined_');
}

/**
 * Makes each cable of Refined Storage its middle, with an arm to each side where
 * it joins another block. The mod puts these together in code.
 */
export function joinCables(pack: Pack): void {
  const arms = new Map<string, string>();
  for (const [id, { loader, color }] of pack.models) {
    if (loader !== "refinedstorage:cable") continue;
    pack.models.set(id, { parent: `${CABLE}/core/${color}` });
    arms.set(id, `${CABLE}/extension/${color}`);
  }
  for (const [block, blockstate] of pack.blocks) {
    if (networkOf(block) !== "refinedstorage") continue;
    const { models } = rulesOf(blockstate);
    const arm = models.map((model) => arms.get(model)).find(Boolean);
    if (!arm) continue;
    const parts = blockstate.multipart ?? [{ apply: blockstate.variants[""] }];
    const reaching = DIRECTIONS.map((side) => ({
      when: { [`joined_${side}`]: true },
      apply: { model: arm, ...FROM_NORTH[side] },
    }));
    pack.blocks.set(block, { multipart: [...parts, ...reaching] });
  }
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
