import assert from "node:assert/strict";
import { test } from "node:test";
import { SeenWorld } from "./seen-world.ts";
import { WorkAhead } from "./work-ahead.ts";
import type { Preview } from "./work-left.ts";
import type { Position } from "./world.ts";

const at = (x: number): Position => ({ x, y: 20, z: 5 });

function preview(id: string, rest: Partial<Preview> = {}): Preview {
  const digs = [{ low: at(0), high: at(3) }];
  const nothing = { areas: [], sites: [], blocks: [] };
  const job = { name: "quarry", turtle: 7, stage: "under way" } as const;
  return { id, arguments: {}, ...job, digs, ...nothing, ...rest };
}

test("a turtle's job is as far as the turtles have seen", () => {
  const seen = new SeenWorld();
  const work = new WorkAhead(seen);
  work.hear([
    preview("goal 1, 1", { turtle: null, stage: "later" }),
    preview("not started 1", { turtle: 8, stage: "not started" }),
    preview("job 1"),
  ]);
  assert.equal(work.shareDoneBy(7), 0);
  seen.see(at(2), null);
  work.blockChanged(at(2));
  assert.equal(work.shareDoneBy(7), 0.25);
  assert.equal(work.shareDoneBy(8), undefined);
});

test("what's shown already stays the same when something is added", () => {
  const work = new WorkAhead(new SeenWorld());
  work.hear([preview("job 1"), preview("job 2", { turtle: 8 })]);
  const [first, second] = work.all;
  work.hear([preview("job 3"), preview("job 2", { turtle: 8 })]);
  assert.equal(work.all[1], second);
  assert.equal(work.all.includes(first as NonNullable<typeof first>), false);
});

test("after a restart, the same ID can be something else", () => {
  const work = new WorkAhead(new SeenWorld());
  work.hear([preview("not started 1", { name: "quarry" })]);
  work.forget();
  work.hear([preview("not started 1", { name: "build" })]);
  assert.deepEqual(
    work.all.map(({ preview: { name } }) => name),
    ["build"],
  );
});

test("only what somebody asked to see counts as not started", () => {
  const work = new WorkAhead(new SeenWorld());
  const asked = preview("not started 1", { stage: "not started" });
  work.hear([preview("job 1"), asked]);
  assert.deepEqual(work.notStarted, [asked]);
});
