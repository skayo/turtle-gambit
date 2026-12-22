import type { Joins } from "../../src/seamless.ts";
import { DIRECTIONS, type Direction } from "../../src/shape.ts";
import { joinsFrom } from "./joins.ts";
import { type Json, type Pack, withNamespace } from "./pack.ts";
import { picturesOfPillar, type Seamless } from "./seamless.ts";

const AROUND_IT = ["north", "east", "south", "west"] as const;
// How a pillar's pictures turn on each side, by the way that it lies.
const TURNS_OF_PILLAR: Record<string, Partial<Record<Direction, number>>> = {
  x: { north: 90, south: 270, up: 270, down: 270 },
  y: { north: 0, east: 0, south: 0, west: 0 },
  z: { east: 90, west: 270, up: 0, down: 180 },
};
const PANE = "minecraft:glass_pane";
const PANE_ARM = /_side(_alt)?$/;

/**
 * Gives the blocks that join up through the mod Athena the models that it makes
 * in code out of the pictures that their blockstates name.
 */
export function joinAthena(pack: Pack): void {
  for (const [block, blockstate] of pack.blocks) {
    const made = blockstateOf(pack, block, blockstate);
    if (made) pack.blocks.set(block, made);
  }
}

function blockstateOf(pack: Pack, block: string, json: Json): Json {
  const { "athena:loader": loader, ctm_textures: textures } = json ?? {};
  if (!loader || !textures) return undefined;
  const joins = json.connect_to ? joinsFrom(json.connect_to) : "same state";
  const add = (name: string, model: Json) => {
    const id = block.replace(":", ":athena/") + name;
    pack.models.set(id, model);
    return id;
  };
  switch (loader) {
    case "athena:ctm": {
      const seamless = Object.fromEntries(
        DIRECTIONS.map((side) => {
          const own = textures[side] ?? textures.default ?? textures;
          return [side, piecesOf(own, joins)];
        }),
      );
      const alone = Object.entries(seamless).map(([side, s]) => [
        side,
        s.alone,
      ]);
      const cube = {
        parent: "minecraft:block/cube",
        textures: Object.fromEntries(alone),
        seamless,
      };
      return { variants: { "": { model: add("", cube) } } };
    }
    case "athena:carpet_ctm": {
      const top = piecesOf(textures, joins);
      const carpet = {
        parent: "minecraft:block/carpet",
        textures: { wool: top.alone },
        seamless: { up: top, down: top },
      };
      return { variants: { "": { model: add("", carpet) } } };
    }
    case "athena:pillar":
    case "athena:limited_pillar": {
      const isUpright = loader === "athena:limited_pillar";
      const side = pillarOf(textures, isUpright ? { same: [] } : "same state");
      if (isUpright) {
        const model = add("", pillarAlong("y", textures.particle, side));
        return { variants: { "": { model } } };
      }
      const variants = Object.keys(TURNS_OF_PILLAR).map((axis) => {
        const pillar = pillarAlong(axis, textures.particle, side);
        return [`axis=${axis}`, { model: add(`_${axis}`, pillar) }];
      });
      return { variants: Object.fromEntries(variants) };
    }
    case "athena:pane_ctm":
    case "athena:pane_pillar": {
      const isPillar = loader === "athena:pane_pillar";
      const picture = (rule: Joins) =>
        isPillar ? pillarOf(textures, rule) : piecesOf(textures, rule);
      return paneOf(pack, textures, (name, parent, straight) => {
        const joined = straight && onEach(picture({ same: straight }));
        return add(name, {
          parent,
          stacks: true,
          textures: {
            pane: textures.particle,
            edge: textures.edge ?? textures.particle,
          },
          ...(joined && { seamless: joined }),
        });
      });
    }
  }
}

function pillarAlong(axis: string, end: string, side: Seamless): Json {
  const turns = TURNS_OF_PILLAR[axis] ?? {};
  const faceOn = (name: Direction) => {
    const rotation = turns[name];
    if (rotation === undefined) return { texture: "#end", cullface: name };
    return { texture: "#side", cullface: name, rotation, seamless: side };
  };
  return {
    textures: { end, side: side.alone },
    elements: [
      {
        from: [0, 0, 0],
        to: [16, 16, 16],
        faces: Object.fromEntries(DIRECTIONS.map((n) => [n, faceOn(n)])),
      },
    ],
  };
}

/**
 * A pane's parts are those of the game's own. An arm whose opposite is there as
 * well has a model that joins up, for which `add` gets the names of both.
 */
function paneOf(
  pack: Pack,
  textures: Json,
  add: (name: string, parent: string, straight?: string[]) => string,
): Json {
  const parts: Json[] = pack.blocks.get(PANE)?.multipart ?? [];
  if (parts.length === 0 || !textures.particle) return undefined;
  return {
    multipart: parts.flatMap(({ when, apply }: Json) => {
      const name = withNamespace(apply.model).replace(/^.*glass_pane/, "");
      const parent = `minecraft:block/template_glass_pane${name}`;
      const alone = { ...apply, model: add(name, parent) };
      const [side = ""] = Object.keys(when ?? {});
      const i = AROUND_IT.indexOf(side as never);
      if (!PANE_ARM.test(name) || i < 0) return [{ when, apply: alone }];
      const across = AROUND_IT[(i + 2) % 4] as string;
      const both = { [side]: "true", [across]: "true" };
      const way = i % 2 === 0 ? "_along_z" : "_along_x";
      const straight = [side, across].toSorted();
      const joined = { ...apply, model: add(name + way, parent, straight) };
      return [
        { when: { ...when, [across]: "false" }, apply: alone },
        { when: both, apply: joined },
      ];
    }),
  };
}

function piecesOf(textures: Json, joins: Joins): Seamless {
  const { particle, empty, vertical, horizontal, center } =
    typeof textures === "string" ? { particle: textures } : textures;
  const alone = withNamespace(particle);
  const others = [empty, vertical, horizontal, center];
  const pictures = others.map((name) => (name ? withNamespace(name) : alone));
  return { alone, pictures: [alone, ...pictures], joins };
}

function pillarOf(textures: Json, joins: Joins): Seamless {
  const [alone, top, center, bottom] = [
    textures.self,
    textures.top,
    textures.center,
    textures.bottom,
  ].map(withNamespace) as [string, string, string, string];
  const pictures = picturesOfPillar(alone, [top, center, bottom]);
  return { alone, pictures, joins };
}

function onEach(side: Seamless): Record<string, Seamless> {
  return Object.fromEntries(AROUND_IT.map((name) => [name, side]));
}
