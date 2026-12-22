import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";
import { zipSync } from "fflate";
import { PNG } from "pngjs";
import { Pack } from "./pack.ts";
import { Sheet } from "./sheet.ts";
import { skyOf } from "./sky.ts";

const folder = mkdtempSync(join(tmpdir(), "sky-"));
after(() => rmSync(folder, { recursive: true }));

function packOf(pictures: Record<string, PNG>): Pack {
  const files = Object.entries(pictures).map(([name, png]) => [
    `assets/minecraft/textures/environment/${name}.png`,
    PNG.sync.write(png),
  ]);
  const jar = join(folder, `${Object.keys(pictures).join("-")}.jar`);
  writeFileSync(jar, zipSync(Object.fromEntries(files)));
  return new Pack([jar]);
}

const SUN = new PNG({ width: 32, height: 32 });
const CLOUDS = new PNG({ width: 4, height: 2 });
CLOUDS.data.fill(255, 0, 8);
CLOUDS.data.fill(255, 6 * 4, 7 * 4);
CLOUDS.data.fill(255, 7 * 4, 7 * 4 + 3); // white, but clear

test("the sky has the sun on the sheet and a row for each row of clouds", () => {
  const sheet = new Sheet();
  sheet.add("something else", () => []);
  const sky = skyOf(packOf({ sun: SUN, clouds: CLOUDS }), sheet);
  assert.deepEqual(sky?.clouds, ["##  ", "  # "]);
  assert.deepEqual(
    sky?.sun,
    [...sheet.add("minecraft:environment/sun", () => []), 0],
    "the same place as asking for it again",
  );
  assert.equal(sky?.sun[2], 2, "as wide as two pictures of a block");
});

test("there's no sky without both pictures", () => {
  assert.equal(skyOf(packOf({ sun: SUN }), new Sheet()), undefined);
  assert.equal(skyOf(packOf({ clouds: CLOUDS }), new Sheet()), undefined);
});
