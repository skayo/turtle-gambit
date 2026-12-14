import assert from "node:assert/strict";
import { test } from "node:test";
import { SeenWorld } from "./seen-world.ts";
import { type Preview, WorkLeft } from "./work-left.ts";
import type { Block, Position } from "./world.ts";

const at = (x: number, y = 20, z = 5): Position => ({ x, y, z });
const block = (name: string, state: Block["state"] = {}): Block => ({
  name,
  state,
});
const STONE = block("minecraft:stone");
const LANTERN = block("minecraft:lantern", { hanging: true });

function workOn(
  preview: Partial<Preview>,
  seen = new SeenWorld(),
): { work: WorkLeft; see: (place: Position, sight: Block | null) => void } {
  const whole: Preview = {
    id: "job 1",
    name: "quarry",
    arguments: {},
    turtle: 7,
    stage: "under way",
    areas: [],
    sites: [],
    digs: [],
    blocks: [],
    ...preview,
  };
  const work = new WorkLeft(whole, seen);
  const see = (place: Position, sight: Block | null) => {
    seen.see(place, sight);
    work.changed(place);
  };
  return { work, see };
}

test("a place is left to dig until a turtle has seen it open", () => {
  const { work, see } = workOn({ digs: [{ low: at(0), high: at(9) }] });
  assert.equal(work.isToDig(at(0)), true);
  see(at(0), STONE);
  assert.equal(work.isToDig(at(0)), true);
  see(at(0), null);
  assert.equal(work.isToDig(at(0)), false);

  const passable = ["minecraft:water", "minecraft:lava"];
  for (const name of [...passable, "computercraft:turtle_advanced"]) {
    see(at(1), block(name));
    assert.equal(work.isToDig(at(1)), false, name);
  }
  assert.deepEqual(
    [at(0), at(1), at(2)].map((place) => work.isOpen(place)),
    [true, true, false],
  );
});

test("a block is left to place until it's there, in whatever state", () => {
  const { work, see } = workOn({
    blocks: [{ position: at(3), block: LANTERN }],
  });
  assert.equal(work.blockFor(at(3)), LANTERN);
  assert.equal(work.blockFor(at(4)), null);
  see(at(3), STONE);
  assert.equal(work.blockFor(at(3)), LANTERN);
  for (const name of ["minecraft:lantern", "amendments:wall_lantern"]) {
    see(at(3), null);
    assert.equal(work.blockFor(at(3)), LANTERN);
    see(at(3), block(name, { hanging: false }));
    assert.equal(work.blockFor(at(3)), null);
  }
});

test("where a block goes, digging out what's there isn't all of it", () => {
  const { work, see } = workOn({
    digs: [{ low: at(3), high: at(3) }],
    blocks: [{ position: at(3), block: LANTERN }],
  });
  for (const sight of [STONE, null]) {
    see(at(3), sight);
    assert.equal(work.shareDone, 0);
  }
  see(at(3), LANTERN);
  assert.equal(work.isToDig(at(3)), false);
  assert.equal(work.shareDone, 1);
});

test("the share that's done counts each place once, and keeps up", () => {
  const seen = new SeenWorld();
  seen.see(at(0), null);
  const digs = [
    { low: at(0), high: at(5) },
    { low: at(4), high: at(7) },
  ];
  const { work, see } = workOn(
    { digs, blocks: [8, 9].map((x) => ({ position: at(x), block: STONE })) },
    seen,
  );
  assert.equal(work.shareDone, 0.1);
  see(at(5), null);
  see(at(8), STONE);
  assert.equal(work.shareDone, 0.3);
  see(at(5), null);
  see(at(30), null);
  assert.equal(work.shareDone, 0.3);
  see(at(5), block("minecraft:gravel"));
  assert.equal(work.shareDone, 0.2);
});

test("work without any place is done", () => {
  assert.equal(workOn({}).work.shareDone, 1);
});
