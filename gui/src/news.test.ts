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
  assert.equal(failed.words, "Turtle 14 failed at build house: no stone");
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
  const summarySince = (hour: number, troubles = "") =>
    summaryOf(all, new Date(2026, 11, 14, hour), troubles);

  assert.equal(
    summarySince(2),
    "While you were away: 2 done, and no turtle needs help. Press T to read",
  );
  assert.equal(summarySince(5), undefined);
});

test("a failure counts for whoever comes back while its turtle needs help", () => {
  const failed = { at: ENDED, words: "", isTrouble: true };
  assert.equal(
    summaryOf([failed], new Date(0), "Turtle 8: Needs help"),
    "While you were away: 0 done. Turtle 8: Needs help. Press T to read",
  );
});
