import type { Job } from "./turtle.ts";
import { calledBy, nameOf } from "./words.ts";

/** Something that a person wants to hear about, such as a job that's done. */
export type News = {
  at: Date;
  words: string;
  isTrouble: boolean;
  /** The turtle that it's about, if it's about one. */
  turtle?: number;
};

export type EndedJob = Pick<Job, "script" | "arguments" | "problem"> & {
  turtle: number;
  state: "done" | "failed";
  /** What its script told, if it told something. */
  report: string | null;
  ended: Date;
};

export type EndedGoal = {
  name: string;
  arguments: Job["arguments"];
  ended: Date;
};

export function newsOfJob(job: EndedJob): News {
  const { turtle, state, problem, report, ended } = job;
  const isTrouble = state === "failed";
  const how = isTrouble ? "failed at" : "is done with";
  const words = `${nameOf({ id: turtle })} ${how} ${calledBy(job)}`;
  const why = isTrouble ? problem : report;
  return {
    at: ended,
    words: why ? `${words}: ${why}` : words,
    isTrouble,
    turtle,
  };
}

export function newsOfGoal({ name, ended, ...goal }: EndedGoal): News {
  const words = `The goal ${calledBy({ script: name, ...goal })} is done`;
  return { at: ended, words, isTrouble: false };
}

/**
 * What happened while nobody was looking, in one line, or nothing. A job that
 * fails holds its turtle up until somebody deals with it. So of those that
 * failed, only the ones among the turtles' troubles still matter.
 */
export function summaryOf(
  all: readonly News[],
  since: Date,
  troubles: string,
): string | undefined {
  const missed = all.filter(({ at }) => at > since);
  if (missed.length === 0) return undefined;
  const done = missed.filter(({ isTrouble }) => !isTrouble).length;
  const now = troubles ? `. ${troubles}` : ", and no turtle needs help";
  return `While you were away: ${done} done${now}. Press T to read`;
}
