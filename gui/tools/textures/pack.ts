import { readFileSync } from "node:fs";
import { unzipSync } from "fflate";

// biome-ignore lint/suspicious/noExplicitAny: mods put every shape of JSON here
export type Json = any;

const WANTED =
  /^(assets\/[^/]+\/(blockstates|models|lang\/en_us\.json)|data\/[^/]+\/tags\/blocks?\/)/;
const TEXTURE = /^assets\/([^/]+)\/textures\/(.+)\.png$/;

/** What a Minecraft install's jars say about its blocks and items. */
export class Pack {
  readonly blocks = new Map<string, Json>();
  readonly models = new Map<string, Json>();
  readonly names: Record<string, string> = {};
  private readonly tags = new Map<string, string[]>();
  private readonly jarOfTexture = new Map<string, string>();

  constructor(jars: readonly string[]) {
    for (const jar of jars) this.read(jar);
  }

  hasTexture(id: string): boolean {
    return this.jarOfTexture.has(id);
  }

  /** The PNG files of these textures. */
  textures(ids: Iterable<string>): Map<string, Uint8Array> {
    const byJar = Map.groupBy(ids, (id) => this.jarOfTexture.get(id) ?? "");
    const found = new Map<string, Uint8Array>();
    for (const [jar, wanted] of byJar) {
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

  /** Every block in a tag, counting the tags inside it. */
  blocksTagged(tag: string, seen = new Set<string>()): Set<string> {
    const blocks = new Set<string>();
    if (seen.has(tag)) return blocks;
    seen.add(tag);
    for (const entry of this.tags.get(tag) ?? []) {
      if (!entry.startsWith("#")) blocks.add(withNamespace(entry));
      else {
        const inner = this.blocksTagged(withNamespace(entry.slice(1)), seen);
        for (const block of inner) blocks.add(block);
      }
    }
    return blocks;
  }

  private read(jar: string): void {
    const files = unzipSync(readFileSync(jar), {
      filter: ({ name }) => {
        const texture = TEXTURE.exec(name);
        if (texture) this.jarOfTexture.set(`${texture[1]}:${texture[2]}`, jar);
        return name.endsWith(".json") && WANTED.test(name);
      },
    });
    for (const [file, bytes] of Object.entries(files)) {
      const json = parse(bytes);
      if (json) this.keep(file.slice(0, -".json".length).split("/"), json);
    }
  }

  private keep([, namespace, kind, ...path]: string[], json: Json): void {
    const id = `${namespace}:${path.join("/")}`;
    if (kind === "blockstates") this.blocks.set(id, json);
    else if (kind === "models") this.models.set(id, json);
    else if (kind === "lang") Object.assign(this.names, json);
    else if (kind === "tags") {
      const tag = `${namespace}:${path.slice(1).join("/")}`;
      const entries = (json.values ?? []).map((value: Json) =>
        typeof value === "string" ? value : value.id,
      );
      this.tags.set(tag, [...(this.tags.get(tag) ?? []), ...entries]);
    }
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
