import {
  type Box,
  type BoxFace,
  DIRECTIONS,
  type Direction,
  type Patch,
  pieceOver,
  plainBox,
  WHOLE_BLOCK,
} from "../../src/shape.ts";
import { seamlessInCtm } from "./ctm.ts";
import { modelDrawnInCode, WOOD } from "./drawn-in-code.ts";
import { seamlessInFusion } from "./fusion.ts";
import { readMaterials, readModelFile } from "./model-file.ts";
import { type Json, type Pack, withNamespace } from "./pack.ts";
import { picturesBeside, type Seamless } from "./seamless.ts";

/** A block model, with each picture it uses listed once. */
export type Model = {
  boxes: Box[];
  /** What a 3D model file adds to the boxes. */
  patches?: Patch[];
  textures: (string | Seamless)[];
};

/** The number of one of a model's textures, which may differ by the face. */
type NumberOf = (
  texture: Json,
  face?: { side: Direction; json: Json },
) => number | undefined;

const NAMED_LIKE_A_LIQUID = /[:/_](still|fluid|liquid|source)([/_]|$)/;

/** A block model as the game puts it together out of a file and its parents. */
export function modelOf(pack: Pack, id: string): Model {
  return modelDrawnInCode(id) ?? read(pack, { parent: id });
}

/** The flat pictures that make up an item's icon, or none if it's a block. */
export function layersOf(pack: Pack, item: string): string[] {
  const parent = item.replace(":", ":item/");
  const textures = texturesOf(familyOf(pack, { parent }));
  const layers: string[] = [];
  for (let i = 0; ; i++) {
    const texture = textureOf(pack, textures, `#layer${i}`);
    if (!texture) return layers;
    layers.push(texture);
  }
}

/**
 * The pictures of a liquid, if this is the model of one. No file says so. But a
 * liquid's model has no shape, and names only the picture of it standing still.
 */
export function liquidOf(
  pack: Pack,
  model: string,
): { still: string; flowing: string } | undefined {
  const family = familyOf(pack, { parent: model });
  if (family.some(({ elements, loader }) => elements || loader)) return;
  const still = textureOf(pack, texturesOf(family), "#particle");
  if (!still || !NAMED_LIKE_A_LIQUID.test(still)) return;
  const flowing = ["flow", "flowing"]
    .flatMap((word) => [
      still.replace(/(still|source)$/, word),
      `${still}_${word}`,
    ])
    .find((name) => name !== still && pack.hasTexture(name));
  return { still, flowing: flowing ?? still };
}

/** How far an item's model is turned from the usual view in an inventory. */
export function guiTurnOf(pack: Pack, model: string): number {
  const family = familyOf(pack, { parent: model });
  const gui = family.find(({ display }) => display?.gui)?.display.gui;
  const degrees = 225 - (gui?.rotation?.[1] ?? 225);
  return (Math.round(degrees / 90) + 4) % 4;
}

function read(pack: Pack, json: Json, inside: readonly Json[] = []): Model {
  const family = familyOf(pack, json);
  const named = texturesOf(family);
  const elements =
    family.find((model) => model.elements?.length)?.elements ??
    joiningCube(pack, family);
  const staysBright = family.some((model) => model.ambientocclusion === false);

  const textures: Model["textures"] = [];
  const numbers = new Map<string, number>();
  const numberOf: NumberOf = (name, face) => {
    const texture = textureOf(pack, named, name);
    if (!texture) return undefined;
    const picture =
      (face && seamlessOf(pack, family, texture, face.side, face.json)) ??
      texture;
    const key = keyOf(picture);
    const known = numbers.get(key);
    if (known !== undefined) return known;
    numbers.set(key, textures.length);
    return textures.push(picture) - 1;
  };
  if (elements) {
    const stacks = family.some((model) => model.stacks);
    const boxes = elements
      .map((e: Json) => (stacks ? withEndsHidden(e) : e))
      .map((e: Json) => boxOf(e, numberOf, staysBright));
    return { boxes, textures };
  }
  const patches = patchesOf(pack, family, numberOf, staysBright);
  if (patches.length > 0) return { boxes: [], patches, textures };

  const parts = partsOf(pack, family);
  // A few mods' models name themselves.
  const path = [...inside, json.parent];
  const isNew = ({ parent }: Json) => !parent || !path.includes(parent);
  const whole = joined(
    parts.filter(isNew).map((part) => read(pack, part, path)),
  );
  if (whole.boxes.length > 0 || whole.patches) return whole;

  // A mod draws this one in code, so it's a cube in any picture it names.
  const any = ["front", "side", "all", "texture", "particle"];
  const picture = [...any, ...Object.keys(named)].find(
    (name) => textureOf(pack, named, `#${name}`) !== undefined,
  );
  if (!picture) return { boxes: [], textures };
  numberOf(`#${picture}`);
  return { boxes: [plainBox(...WHOLE_BLOCK)], textures };
}

/**
 * How a picture on one side of a model joins up, by what the model says itself or
 * by the notes beside its file. `family` is the model and its parents.
 */
function seamlessOf(
  pack: Pack,
  family: readonly Json[],
  texture: string,
  side: Direction,
  face: Json,
): Seamless | undefined {
  const given =
    face.seamless ?? family.find(({ seamless }) => seamless)?.seamless[side];
  if (given) return given.alone === texture ? given : undefined;
  const { fusion, ctm } = pack.textureNotes.get(texture) ?? {};
  if (fusion?.type === "connecting") {
    return seamlessInFusion(family, texture, face, fusion);
  }
  return ctm && seamlessInCtm(pack, texture, ctm);
}

/** A part whose top and bottom hide behind the same part of the same block. */
function withEndsHidden({ faces = {}, ...element }: Json): Json {
  const { up, down } = faces;
  return {
    ...element,
    faces: {
      ...faces,
      ...(up && { up: { cullface: "up", ...up } }),
      ...(down && { down: { cullface: "down", ...down } }),
    },
  };
}

function boxOf(element: Json, numberOf: NumberOf, staysBright: boolean): Box {
  const { from, to, rotation, shade, neoforge_data: shared = {} } = element;
  const box: Box = { from, to, faces: [] };
  if (rotation?.angle) {
    const { origin = [8, 8, 8], axis, angle, rescale } = rotation;
    box.tilt = { origin, axis, angle, ...(rescale && { stretch: true }) };
  }
  if (shade === false) box.isEvenlyLit = true;
  if (staysBright || shared.ambient_occlusion === false) box.staysBright = true;

  box.faces = DIRECTIONS.flatMap((direction): BoxFace[] => {
    const face = element.faces?.[direction];
    const tile =
      face && numberOf(face.texture, { side: direction, json: face });
    if (tile === undefined) return [];
    const usual = pieceOver(direction, box);
    const isUsual = usual.every((end, i) => end === (face.uv?.[i] ?? end));
    const piece: number[] = isUsual ? [] : face.uv;
    const hiddenFrom = DIRECTIONS.includes(face.cullface)
      ? face.cullface
      : null;
    const quarters = ((face.rotation ?? 0) / 90) % 4;
    const { color } = face.neoforge_data ?? shared;
    const isTinted = (face.tintindex ?? -1) >= 0;
    // Its first two digits say how opaque it is.
    const tint = color ? Number.parseInt(color.slice(2), 16) : isTinted;
    return [
      [direction, tile, hiddenFrom as Direction, tint, quarters, ...piece],
    ];
  });
  return box;
}

/** The pieces of a 3D model file, if that is where a model has its shape. */
function patchesOf(
  pack: Pack,
  family: readonly Json[],
  numberOf: NumberOf,
  staysBright: boolean,
): Patch[] {
  const settings = Object.assign({}, ...family.toReversed());
  if (!/:(ie_)?obj$/.test(settings.loader)) return [];
  const path = withNamespace(settings.model);
  const file = pack.modelFiles.get(path);
  if (!file) return [];

  const { library = "", pieces } = readModelFile(file);
  const beside = path.slice(0, path.lastIndexOf("/") + 1) + library;
  const named = library.includes(":") ? library : beside;
  const materials = readMaterials(
    pack.modelFiles.get(withNamespace(settings.mtl_override ?? named)) ?? "",
  );
  const isShown: Record<string, boolean> = Object.assign(
    {},
    ...family.map(({ visibility }) => visibility).toReversed(),
  );
  return pieces.flatMap(({ corners, uv, partOf, material }): Patch[] => {
    if (partOf.some((part) => isShown[part] === false)) return [];
    const { picture, tint = false } = materials.get(material) ?? {};
    const tile = numberOf(picture);
    if (tile === undefined) return [];
    return [
      {
        corners,
        uv: settings.flip_v ? uv.map(([u, v]) => [u, 1 - v]) : uv,
        tile,
        tint,
        ...(settings.shade_quads === false && { isEvenlyLit: true }),
        ...(staysBright && { staysBright }),
      },
    ];
  });
}

/** XyCraft's blocks that join up are a cube in one picture, some over a glow. */
function joiningCube(pack: Pack, family: readonly Json[]): Json[] | undefined {
  const model = family.find(
    ({ loader }) => loader === "xycraft_core:connected_textures",
  );
  if (!model) return undefined;
  const cubeIn = (texture: string, tintindex: number, seamless?: Seamless) => ({
    from: WHOLE_BLOCK[0],
    to: WHOLE_BLOCK[1],
    faces: Object.fromEntries(
      DIRECTIONS.map((side) => [
        side,
        { texture, tintindex, cullface: side, seamless },
      ]),
    ),
  });
  const named = texturesOf(family);
  const alone = textureOf(pack, named, "#texture_single") ?? "";
  const joined = textureOf(pack, named, "#texture_connected");
  return [
    cubeIn("#base", model.base_tint_index),
    cubeIn(
      "#texture_single",
      model.tint_index,
      joined
        ? {
            alone,
            pictures: picturesBeside(alone, joined),
            joins: { same: [] },
          }
        : undefined,
    ),
  ];
}

/** A model and its parents, the youngest first. */
function familyOf(pack: Pack, json: Json): Json[] {
  const family: Json[] = [json];
  const seen = new Set<string>();
  for (let parent = json.parent; parent; ) {
    const id = withNamespace(parent);
    if (seen.has(id)) break;
    seen.add(id);
    const model = pack.models.get(id);
    if (!model) break;
    family.push(model);
    parent = model.parent;
  }
  return family;
}

function texturesOf(family: readonly Json[]): Record<string, Json> {
  return Object.assign({}, ...family.map((m) => m.textures).toReversed());
}

/** The models that a mod's loader puts together into one, wherever it names them. */
function partsOf(pack: Pack, family: readonly Json[]): Json[] {
  for (const { loader, children, parent, textures, ...rest } of family) {
    if (!loader) continue;
    if (/^sophisticatedstorage:(limited_)?barrel$/.test(loader)) {
      return layersOfBarrel(family);
    }
    if (loader === "sophisticatedstorage:simple_composite") {
      // Unlike the parts of other loaders, these take the pictures of the whole.
      const named = texturesOf(family);
      return Object.values(rest.parts).map((part: Json) => ({
        ...part,
        textures: named,
      }));
    }
    const parts = Object.values(children ?? rest).flatMap((part): Json[] => {
      if (typeof part !== "string") return isModel(part) ? [part] : [];
      return pack.models.has(withNamespace(part)) ? [{ parent: part }] : [];
    });
    if (parts.length > 0) return parts;
  }
  return [];
}

/** The wood of one of Sophisticated Storage's barrels, and the metal on it. */
function layersOfBarrel(family: readonly Json[]): Json[] {
  const oldestFirst = family.toReversed();
  return ["base", "tier"].map((layer) => {
    const given = [
      ...oldestFirst.map((model) => model.model_parts?.[layer]),
      ...oldestFirst.map((model) => model.wood_overrides?.[WOOD]?.[layer]),
    ].filter(Boolean);
    return {
      parent: given.findLast(({ model }) => model)?.model,
      textures: Object.assign({}, ...given.map(({ textures }) => textures)),
    };
  });
}

function keyOf(texture: string | Seamless): string {
  return typeof texture === "string" ? texture : JSON.stringify(texture);
}

function isModel(part: Json): boolean {
  return Boolean(part?.parent || part?.elements || part?.loader);
}

function joined(models: readonly Model[]): Model {
  const all = models.flatMap((model) => model.textures);
  const textures = [...new Map(all.map((t) => [keyOf(t), t])).values()];
  const numbers = new Map(textures.map((texture, i) => [keyOf(texture), i]));
  const numberIn = (model: Model, tile: number) =>
    numbers.get(keyOf(model.textures[tile] ?? "")) ?? -1;
  const boxes = models.flatMap((model) =>
    model.boxes.map((box) => ({
      ...box,
      faces: box.faces.map(
        ([direction, tile, ...rest]): BoxFace => [
          direction,
          numberIn(model, tile),
          ...rest,
        ],
      ),
    })),
  );
  const patches = models.flatMap((model) =>
    (model.patches ?? []).map((patch) => ({
      ...patch,
      tile: numberIn(model, patch.tile),
    })),
  );
  return { boxes, ...(patches.length > 0 && { patches }), textures };
}

function textureOf(
  pack: Pack,
  textures: Record<string, Json>,
  name: Json,
): string | undefined {
  for (let hops = 0; typeof name === "string" && hops < 10; hops++) {
    if (!name.startsWith("#")) {
      const id = withNamespace(name);
      return pack.hasTexture(id) ? id : undefined;
    }
    const next = textures[name.slice(1)];
    name = next?.sprite ?? next;
  }
}
