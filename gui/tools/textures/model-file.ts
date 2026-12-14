import type { Patch, Point } from "../../src/shape.ts";

type Piece = Pick<Patch, "corners" | "uv"> & {
  /** Its object, such as "wheel", and its group in that, as "wheel/spokes". */
  partOf: readonly string[];
  material: string;
};

/** Its picture is a name, or a # and what the model calls it. */
type Material = { picture?: string; tint: Patch["tint"] };

const WHITE = 0xffffff;

/** Reads an .obj file, and the name of the file with its materials. */
export function readModelFile(file: string): {
  library: string | undefined;
  pieces: Piece[];
} {
  const points: Point[] = [];
  const places: [number, number][] = [];
  const pieces: Piece[] = [];
  let library: string | undefined;
  let material = "";
  let [object, group] = ["", ""];

  for (const [command, ...values] of linesOf(file)) {
    // Finer steps than these would only make the index larger.
    const [x = 0, y = 0, z = 0] = values.map(
      (value) => Math.round(Number(value) * 1e4) / 1e4,
    );
    switch (command) {
      case "mtllib":
        library = values[0];
        break;
      case "usemtl":
        material = values[0] ?? "";
        break;
      case "o":
        [object = "", group] = [values[0], ""];
        break;
      case "g":
        group = values[0] ?? "";
        break;
      case "v":
        points.push([x, y, z]);
        break;
      case "vt":
        places.push([x, y]);
        break;
      case "f": {
        const corners = values.map((corner) => corner.split("/").map(Number));
        pieces.push({
          corners: corners.map(([i]) => counted(points, i) ?? [0, 0, 0]),
          uv: corners.map(([, i]) => counted(places, i) ?? [0, 0]),
          partOf: object ? [object, `${object}/${group}`] : [group],
          material,
        });
      }
    }
  }
  return { library, pieces };
}

/** Reads an .mtl file. */
export function readMaterials(file: string): Map<string, Material> {
  const materials = new Map<string, Material>();
  let material: Material = { tint: false };
  for (const [command, ...values] of linesOf(file)) {
    switch (command) {
      case "newmtl":
        material = { tint: false };
        materials.set(values[0] ?? "", material);
        break;
      case "map_Kd":
        material.picture = values.at(-1);
        break;
      case "Kd": {
        const [red = 0, green = 0, blue = 0] = values.map((share) =>
          Math.round(Number(share) * 255),
        );
        const color = (red << 16) | (green << 8) | blue;
        if (color !== WHITE && material.tint !== true) material.tint = color;
        break;
      }
      case "forge_TintIndex":
      case "neoforge_TintIndex":
        if (Number(values[0]) >= 0) material.tint = true;
    }
  }
  return materials;
}

function linesOf(file: string): string[][] {
  return file
    .split(/\r?\n/)
    .map((line) => line.trim().split(/\s+/))
    .filter(([command]) => command && !command.startsWith("#"));
}

/** A thing in a list that counts from 1, or from its end if it's below 0. */
function counted<T>(list: readonly T[], number = 0): T | undefined {
  return number < 0 ? list.at(number) : list[number - 1];
}
