import type { Job } from "./turtle.ts";
import { aboutOf, nameOf } from "./words.ts";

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
  const how = isTrouble ? "needs help with" : "is done with";
  const words = `${nameOf({ id: turtle })} ${how} ${called(job)}`;
  const why = isTrouble ? problem : report;
  return {
    at: ended,
    words: why ? `${words}: ${why}` : words,
    isTrouble,
    turtle,
  };
}

export function newsOfGoal({ name, ended, ...goal }: EndedGoal): News {
  const words = `The goal ${called({ script: name, ...goal })} is done`;
  return { at: ended, words, isTrouble: false };
}

/** What happened while nobody was looking, in one line, or nothing. */
export function summaryOf(
  all: readonly News[],
  since: Date,
): string | undefined {
  const missed = all.filter(({ at }) => at > since);
  const failed = missed.filter(({ isTrouble }) => isTrouble).length;
  const done = missed.length - failed;
  const parts = [done > 0 && `${done} done`, failed > 0 && `${failed} failed`];
  const counts = parts.filter(Boolean).join(" and ");
  return counts && `While you were away: ${counts}. Press T to read`;
}

function called(job: Pick<Job, "script" | "arguments">): string {
  return [job.script, aboutOf(job)].filter(Boolean).join(" ");
}
