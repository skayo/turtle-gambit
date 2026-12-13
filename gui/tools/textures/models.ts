import {
  boxFace,
  DIRECTIONS,
  type Direction,
  type Point,
  type Quad,
  WHOLE_PICTURE,
} from "../../src/shape.ts";
import { type Json, type Pack, withNamespace } from "./pack.ts";

export type Face = { texture: string; isTinted: boolean };
export type ModelQuad = Omit<Quad, "tile"> & Face;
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

/** Every face of a block model, each with the part of a texture it shows. */
export function quadsOf(pack: Pack, id: string): ModelQuad[] {
  const model = modelOf(pack, id);
  return model.elements.flatMap(({ from, to, faces }) =>
    DIRECTIONS.flatMap((direction) => {
      const face = faces?.[direction];
      const texture = textureOf(pack, model, face?.texture);
      if (!texture) return [];
      const uv = face.uv ?? uvFrom(direction, from, to);
      return {
        direction,
        corners: boxFace(direction, inBlocks(from), inBlocks(to)),
        uv: cornersOn(uv, face.rotation ?? 0),
        texture,
        isTinted: face.tintindex !== undefined,
      };
    }),
  );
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

function inBlocks([x, y, z]: Point): Point {
  return [x / 16, y / 16, z / 16];
}

// A face without its own piece of the picture shows the piece it would cover if
// the picture were laid over that whole side of the block.
function uvFrom(
  direction: Direction,
  [x0, y0, z0]: Point,
  [x1, y1, z1]: Point,
): number[] {
  switch (direction) {
    case "up":
      return [x0, z0, x1, z1];
    case "down":
      return [x0, 16 - z1, x1, 16 - z0];
    case "north":
      return [16 - x1, 16 - y1, 16 - x0, 16 - y0];
    case "south":
      return [x0, 16 - y1, x1, 16 - y0];
    case "west":
      return [z0, 16 - y1, z1, 16 - y0];
    case "east":
      return [16 - z1, 16 - y1, 16 - z0, 16 - y0];
  }
}

function cornersOn(
  [left = 0, top = 0, right = 16, bottom = 16]: number[],
  rotation: number,
): Quad["uv"] {
  const piece = WHOLE_PICTURE.map(
    ([u, v]) => [(u ? right : left) / 16, (v ? bottom : top) / 16] as const,
  );
  const turns = rotation / 90;
  return piece.map((_, i) => piece[(i + turns) % 4] ?? [0, 0]);
}

function volumeOf({ from = [0, 0, 0], to = [0, 0, 0] }: Json): number {
  return (to[0] - from[0]) * (to[1] - from[1]) * (to[2] - from[2]);
}
