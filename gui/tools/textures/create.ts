import { DIRECTIONS, type Direction } from "../../src/shape.ts";
import { type Pack, withModels } from "./pack.ts";
import { type Layout, picturesIn, type Seamless } from "./seamless.ts";

/** A picture and the file that Create shows instead of it, each in block/. */
type Shift = { from: string; to?: string; layout: Layout };
type Joined = { blocks: RegExp; sides?: Shift; ends?: Shift };

const CASING =
  /^create:(andesite|brass|copper|shadow_steel|refined_radiance)_casing$/;
const WOODS =
  "oak|spruce|birch|acacia|jungle|dark_oak|mangrove|crimson|warped|cherry|bamboo";
const FRAME = "palettes/framed_glass";

/**
 * Which of Create's blocks join up is only in its code. Each joins the same
 * block, unless what covers the other's face joins it too. "*" stands for what
 * the pattern caught.
 */
const JOINED: readonly Joined[] = [
  {
    blocks: CASING,
    sides: { from: "*_casing", layout: "createAllAround" },
    ends: { from: "*_casing", layout: "createAllAround" },
  },
  {
    blocks: /^create:railway_casing$/,
    sides: { from: "railway_casing_side", layout: "createAllAround" },
    ends: { from: "railway_casing", layout: "createAllAround" },
  },
  {
    blocks: /^create:framed_glass(_pane)?$/,
    sides: { from: FRAME, layout: "createAllAround" },
    ends: { from: FRAME, layout: "createAllAround" },
  },
  {
    blocks: /^create:horizontal_framed_glass(_pane)?$/,
    sides: {
      from: FRAME,
      to: "palettes/horizontal_framed_glass",
      layout: "createSideways",
    },
    ends: { from: FRAME, layout: "createAllAround" },
  },
  {
    blocks: /^create:vertical_framed_glass(_pane)?$/,
    sides: {
      from: FRAME,
      to: "palettes/vertical_framed_glass",
      layout: "createUpright",
    },
  },
  {
    blocks: new RegExp(`^create:(${WOODS}|ornate_iron)_window(_pane)?$`),
    sides: { from: "palettes/*_window", layout: "createUpright" },
  },
  {
    blocks: /^create:industrial_iron_window(_pane)?$/,
    sides: {
      from: "palettes/industrial_iron_window",
      layout: "createRectangle",
    },
  },
  {
    blocks: /^create:layered_(\w+)$/,
    sides: {
      from: "palettes/stone_types/layered/*_cut_layered",
      layout: "createSideways",
    },
    ends: {
      from: "palettes/stone_types/cap/*_cut_cap",
      layout: "createAllAround",
    },
  },
];

/** Tells the models of Create's blocks how they join up. */
export function joinCreate(pack: Pack): void {
  for (const [block, blockstate] of pack.blocks) {
    for (const { blocks, sides, ends } of JOINED) {
      const [found, name = ""] = blocks.exec(block) ?? [];
      if (!found) continue;
      const isPane = block.endsWith("_pane");
      const seamlessOn = (side: Direction): [Direction, Seamless][] => {
        const shift = side === "up" || side === "down" ? ends : sides;
        const seamless = shift && seamlessIn(pack, shift, name, isPane);
        return seamless ? [[side, seamless]] : [];
      };
      const seamless = Object.fromEntries(DIRECTIONS.flatMap(seamlessOn));
      pack.blocks.set(
        block,
        withModels(blockstate, (model) => {
          const id = `${model}/of/${block.replace(":", "/")}`;
          pack.models.set(id, { parent: model, seamless });
          return id;
        }),
      );
    }
  }
}

function seamlessIn(
  pack: Pack,
  { from, to = from, layout }: Shift,
  name: string,
  evenCovered: boolean,
): Seamless | undefined {
  const [alone, joined] = [from, `${to}_connected`].map(
    (path) => `create:block/${path.replace("*", name)}`,
  ) as [string, string];
  if (!pack.hasTexture(joined)) return undefined;
  const joins = { same: [] };
  return {
    alone,
    pictures: picturesIn(joined, layout),
    joins: evenCovered ? joins : { uncovered: joins },
  };
}
