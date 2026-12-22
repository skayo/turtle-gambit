import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { unzipSync } from "fflate";
import type { Picture } from "./tile.ts";

// biome-ignore lint/suspicious/noExplicitAny: mods put every shape of JSON here
export type Json = any;

const WANTED =
  /^assets\/[^/]+\/(blockstates|models|lang\/en_us\.json|fusion\/model_modifiers)/;
const MODEL_FILE = /^assets\/([^/]+)\/(.+\.(obj|mtl)(\.ie)?)$/;
const POT_RECIPE = /^data\/(?=.*botany)[^/]+\/recipe\/.+\.json$/;
const TEXTURE = /^assets\/([^/]+)\/textures\/(.+)\.png(\.mcmeta)?$/;

/**
 * What a Minecraft install says about its blocks and items, in its jars and in
 * folders laid out like one. What comes later replaces what came before.
 */
export class Pack {
  readonly blocks = new Map<string, Json>();
  readonly models = new Map<string, Json>();
  /** The text of each 3D model file, and of the materials it uses. */
  readonly modelFiles = new Map<string, string>();
  readonly names: Record<string, string> = {};
  /** What Botany Pots can hold, by the file that says so. */
  readonly potRecipes = new Map<string, Json>();
  /** What the mod Fusion changes about the models of some blocks. */
  readonly fusionFixes: Json[] = [];
  /** What a texture's own file says about it, such as how it's animated. */
  readonly textureNotes = new Map<string, Json>();
  /** The pictures that a mod's code draws, which are in no file. */
  readonly drawnInCode = new Map<string, Picture>();
  private readonly homeOfTexture = new Map<string, string>();

  constructor(homes: readonly string[]) {
    for (const home of homes) this.read(home);
  }

  hasTexture(id: string): boolean {
    return this.homeOfTexture.has(id) || this.drawnInCode.has(id);
  }

  /** The PNG files of these textures. */
  textures(ids: Iterable<string>): Map<string, Uint8Array> {
    const byHome = Map.groupBy(ids, (id) => this.homeOfTexture.get(id));
    const found = new Map<string, Uint8Array>();
    for (const [home, wanted] of byHome) {
      if (!home) continue;
      const idOfFile = new Map(wanted.map((id) => [fileOfTexture(id), id]));
      const files = filesIn(home, (file) => idOfFile.has(file));
      for (const [file, png] of Object.entries(files)) {
        found.set(idOfFile.get(file) as string, png);
      }
    }
    return found;
  }

  private read(home: string): void {
    const files = filesIn(home, (file) => {
      const [, namespace, path, notes] = TEXTURE.exec(file) ?? [];
      if (path && !notes) this.homeOfTexture.set(`${namespace}:${path}`, home);
      const isJson = file.endsWith(".json") && WANTED.test(file);
      const isWanted = isJson || MODEL_FILE.test(file) || POT_RECIPE.test(file);
      return Boolean(notes) || isWanted;
    });
    for (const [file, bytes] of Object.entries(files)) {
      const [, owner, path] = MODEL_FILE.exec(file) ?? [];
      if (path) {
        const text = new TextDecoder().decode(bytes);
        this.modelFiles.set(`${owner}:${path}`, text);
        continue;
      }
      const json = parse(bytes);
      const [, namespace, texture] = TEXTURE.exec(file) ?? [];
      if (!json) continue;
      if (texture) this.textureNotes.set(`${namespace}:${texture}`, json);
      else if (POT_RECIPE.test(file)) this.potRecipes.set(file, json);
      else this.keep(file.slice(0, -".json".length).split("/"), json);
    }
  }

  private keep([, namespace, kind, ...path]: string[], json: Json): void {
    const id = `${namespace}:${path.join("/")}`;
    if (kind === "blockstates") this.blocks.set(id, json);
    else if (kind === "models") this.models.set(id, json);
    else if (kind === "lang") Object.assign(this.names, json);
    else if (kind === "fusion") this.fusionFixes.push(json);
  }
}

export function withNamespace(id: string): string {
  return id.includes(":") ? id : `minecraft:${id}`;
}

/** A blockstate with other models in the places of its own. */
export function withModels(
  json: Json,
  change: (model: string) => string,
): Json {
  if (Array.isArray(json)) return json.map((part) => withModels(part, change));
  if (typeof json !== "object" || json === null) return json;
  return Object.fromEntries(
    Object.entries(json).map(([key, value]) => [
      key,
      key === "model"
        ? change(withNamespace(String(value)))
        : withModels(value, change),
    ]),
  );
}

/** The files in a jar or a folder that somebody wants, by their paths in it. */
function filesIn(
  home: string,
  isWanted: (file: string) => boolean,
): Record<string, Uint8Array> {
  if (!statSync(home).isDirectory()) {
    const filter = ({ name }: { name: string }) => isWanted(name);
    return unzipSync(readFileSync(home), { filter });
  }
  const files = readdirSync(home, { recursive: true, encoding: "utf8" });
  return Object.fromEntries(
    files
      .filter(isWanted)
      .map((file) => [file, readFileSync(join(home, file))]),
  );
}

function fileOfTexture(id: string): string {
  const [namespace, path] = id.split(":");
  return `assets/${namespace}/textures/${path}.png`;
}

// A few mods ship files that aren't valid JSON, and the game skips those too.
function parse(bytes: Uint8Array): Json | undefined {
  try {
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return undefined;
  }
}
