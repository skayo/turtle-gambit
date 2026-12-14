import assert from "node:assert/strict";
import { test } from "node:test";
import { type EndedJob, newsOfGoal, newsOfJob, summaryOf } from "./news.ts";

const ENDED = new Date("2026-12-14T03:00:00");
const BUILT: EndedJob = {
  turtle: 14,
  script: "build",
  arguments: { plan: "house", x: 1, y: 64, z: 2 },
  state: "done",
  problem: null,
  report: "224 blocks are in place",
  ended: ENDED,
};

test("a job that's over says whose it was, and how it went", () => {
  assert.deepEqual(newsOfJob(BUILT), {
    at: ENDED,
    words: "Turtle 14 is done with build house: 224 blocks are in place",
    isTrouble: false,
    turtle: 14,
  });
  const quiet = newsOfJob({ ...BUILT, arguments: {}, report: null });
  assert.equal(quiet.words, "Turtle 14 is done with build");

  const failed = newsOfJob({ ...BUILT, state: "failed", problem: "no stone" });
  assert.equal(failed.words, "Turtle 14 needs help with build house: no stone");
  assert.equal(failed.isTrouble, true);
});

test("a goal is news once it's done", () => {
  const goal = { name: "quarry", arguments: { mine: "hill" }, ended: ENDED };
  assert.equal(newsOfGoal(goal).words, "The goal quarry hill is done");
});

test("whoever comes back hears how much they missed", () => {
  const at = (hour: number, isTrouble = false) => ({
    at: new Date(2026, 11, 14, hour),
    words: "",
    isTrouble,
  });
  const all = [at(1), at(3), at(4, true), at(5)];
  const summarySince = (hour: number) =>
    summaryOf(all, new Date(2026, 11, 14, hour));

  assert.equal(
    summarySince(2),
    "While you were away: 2 done and 1 failed. Press T to read",
  );
  assert.match(summarySince(4) ?? "", /^While you were away: 1 done\./);
  assert.equal(summarySince(5), "");
});
