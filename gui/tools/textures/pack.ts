import { readFileSync } from "node:fs";
import { unzipSync } from "fflate";
import type { Picture } from "./tile.ts";

// biome-ignore lint/suspicious/noExplicitAny: mods put every shape of JSON here
export type Json = any;

const WANTED = /^assets\/[^/]+\/(blockstates|models|lang\/en_us\.json)/;
const MODEL_FILE = /^assets\/([^/]+)\/(.+\.(obj|mtl)(\.ie)?)$/;
const TEXTURE = /^assets\/([^/]+)\/textures\/(.+)\.png(\.mcmeta)?$/;

/** What a Minecraft install's jars say about its blocks and items. */
export class Pack {
  readonly blocks = new Map<string, Json>();
  readonly models = new Map<string, Json>();
  /** The text of each 3D model file, and of the materials it uses. */
  readonly modelFiles = new Map<string, string>();
  readonly names: Record<string, string> = {};
  /** What a texture's own file says about it, such as how it's animated. */
  readonly textureNotes = new Map<string, Json>();
  /** The pictures that a mod's code draws, which are in no file. */
  readonly drawnInCode = new Map<string, Picture>();
  private readonly jarOfTexture = new Map<string, string>();

  constructor(jars: readonly string[]) {
    for (const jar of jars) this.read(jar);
  }

  hasTexture(id: string): boolean {
    return this.jarOfTexture.has(id) || this.drawnInCode.has(id);
  }

  /** The PNG files of these textures. */
  textures(ids: Iterable<string>): Map<string, Uint8Array> {
    const byJar = Map.groupBy(ids, (id) => this.jarOfTexture.get(id));
    const found = new Map<string, Uint8Array>();
    for (const [jar, wanted] of byJar) {
      if (!jar) continue;
      const idOfFile = new Map(wanted.map((id) => [fileOfTexture(id), id]));
      const files = unzipSync(readFileSync(jar), {
        filter: ({ name }) => idOfFile.has(name),
      });
      for (const [file, png] of Object.entries(files)) {
        found.set(idOfFile.get(file) as string, png);
      }
    }
    return found;
  }

  private read(jar: string): void {
    const files = unzipSync(readFileSync(jar), {
      filter: ({ name }) => {
        const [, namespace, path, notes] = TEXTURE.exec(name) ?? [];
        if (path && !notes) this.jarOfTexture.set(`${namespace}:${path}`, jar);
        const isJson = name.endsWith(".json") && WANTED.test(name);
        return Boolean(notes) || isJson || MODEL_FILE.test(name);
      },
    });
    for (const [file, bytes] of Object.entries(files)) {
      const [, home, path] = MODEL_FILE.exec(file) ?? [];
      if (path) {
        this.modelFiles.set(`${home}:${path}`, new TextDecoder().decode(bytes));
        continue;
      }
      const json = parse(bytes);
      const [, namespace, texture] = TEXTURE.exec(file) ?? [];
      if (!json) continue;
      if (texture) this.textureNotes.set(`${namespace}:${texture}`, json);
      else this.keep(file.slice(0, -".json".length).split("/"), json);
    }
  }

  private keep([, namespace, kind, ...path]: string[], json: Json): void {
    const id = `${namespace}:${path.join("/")}`;
    if (kind === "blockstates") this.blocks.set(id, json);
    else if (kind === "models") this.models.set(id, json);
    else if (kind === "lang") Object.assign(this.names, json);
  }
}

export function withNamespace(id: string): string {
  return id.includes(":") ? id : `minecraft:${id}`;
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
