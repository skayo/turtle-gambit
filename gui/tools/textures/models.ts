import { type Json, type Pack, withNamespace } from "./pack.ts";

export type Face = { texture: string; isTinted: boolean };
export type Faces = { top: Face; side: Face; bottom: Face };

type Model = { textures: Record<string, Json>; elements: Json[] };

/** The textures on a block's top, side, and bottom, as the game draws them. */
export function facesOf(pack: Pack, block: string): Faces | undefined {
  const id = firstModel(pack.blocks.get(block));
  if (!id) return undefined;
  const model = modelOf(pack, id);
  const body = model.elements.toSorted((a, b) => volumeOf(b) - volumeOf(a))[0];

  const onBody = (...directions: string[]): Face | undefined => {
    for (const direction of directions) {
      const face = body?.faces?.[direction];
      const texture = textureOf(pack, model, face?.texture);
      if (texture) return { texture, isTinted: face.tintindex !== undefined };
    }
  };
  const side = onBody("north", "south", "west", "east") ?? anyFace(pack, model);
  if (!side) return undefined;
  return {
    top: onBody("up") ?? side,
    side,
    bottom: onBody("down") ?? onBody("up") ?? side,
  };
}

/** The flat pictures that make up an item's icon, or none if it's a block. */
export function layersOf(pack: Pack, item: string): string[] {
  const [namespace, path] = item.split(":");
  const model = modelOf(pack, `${namespace}:item/${path}`);
  const layers: string[] = [];
  for (let i = 0; ; i++) {
    const texture = textureOf(pack, model, `#layer${i}`);
    if (!texture) return layers;
    layers.push(texture);
  }
}

function firstModel(state: Json): string | undefined {
  const choices = state?.multipart
    ? state.multipart.map((part: Json) => part.apply)
    : Object.values(state?.variants ?? {});
  const [first] = [choices[0]].flat();
  return first?.model && withNamespace(first.model);
}

function modelOf(pack: Pack, id: string): Model {
  const model: Model = { textures: {}, elements: [] };
  const seen = new Set<string>();
  for (let next: string | undefined = id; next && !seen.has(next); ) {
    seen.add(next);
    const json: Json = pack.models.get(next);
    model.textures = { ...json?.textures, ...model.textures };
    if (model.elements.length === 0) model.elements = json?.elements ?? [];
    next = json?.parent && withNamespace(json.parent);
  }
  return model;
}

function anyFace(pack: Pack, model: Model): Face | undefined {
  const keys = ["front", "side", "all", "texture", "particle"];
  for (const key of [...keys, ...Object.keys(model.textures)]) {
    const texture = textureOf(pack, model, `#${key}`);
    if (texture) return { texture, isTinted: false };
  }
}

function textureOf(pack: Pack, model: Model, name: Json): string | undefined {
  for (let hops = 0; typeof name === "string" && hops < 10; hops++) {
    if (!name.startsWith("#")) {
      const id = withNamespace(name);
      return pack.hasTexture(id) ? id : undefined;
    }
    const next = model.textures[name.slice(1)];
    name = next?.sprite ?? next;
  }
}

function volumeOf({ from = [0, 0, 0], to = [0, 0, 0] }: Json): number {
  return (to[0] - from[0]) * (to[1] - from[1]) * (to[2] - from[2]);
}
