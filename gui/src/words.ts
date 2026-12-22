import type { Answer, Verdict } from "./answer.ts";
import type { Fleet } from "./fleet.ts";
import { nameFromId } from "./names.ts";
import type { Control, Job, Totals, Turtle } from "./turtle.ts";
import type { Preview } from "./work-left.ts";
import { movesBetween } from "./world.ts";

/** For a place where no turtle has looked. */
export const NOT_SEEN = "Not seen yet";

/** For a block that a turtle is going to place. */
export const NOT_PLACED = "Not placed yet";

export type Status = {
  /** A word or two for the map, or nothing while the turtle works. */
  brief: string;
  full: string;
  isTrouble: boolean;
};

/** A line under the list of turtles. */
export type Notice = { words: string; isTrouble: boolean };

export function nameOf({ id }: Pick<Turtle, "id">): string {
  return `Turtle ${id}`;
}

export function heightOf({ position }: Pick<Turtle, "position">): string {
  return `y ${position.y}`;
}

type Known = Pick<Fleet, "link" | "turtles" | "unplaced">;

/** The page has the same words before any code runs. */
const LOADING = "Loading the map...";
const LOST = "The control server isn't answering. Trying again...";

/** What to say that isn't about a turtle in the list. */
export function noticesOf(fleet: Known): readonly Notice[] {
  const { link, turtles, unplaced } = fleet;
  if (link === "lost") return [{ words: LOST, isTrouble: true }];
  if (link === "loading") return [{ words: LOADING, isTrouble: false }];
  if (turtles.length + unplaced.length === 0) {
    return [{ words: "No turtle has connected yet", isTrouble: false }];
  }
  return unplaced.map((id) => ({
    words: `Tell turtle ${id} where it is: turtles position ${id} X Y Z FACING`,
    isTrouble: false,
  }));
}

/** What's wrong with any of the turtles, or nothing. */
export function troublesOf({ turtles }: Known, now: Date): string {
  const troubles = turtles.flatMap((turtle) => {
    const { full, isTrouble } = statusOf(turtle, now);
    return isTrouble ? [`${nameOf(turtle)}: ${full}`] : [];
  });
  return troubles.join(", ");
}

/** For the browser's tab. */
export function titleOf(fleet: Known, now: Date): string {
  if (fleet.link === "lost") return LOST;
  return troublesOf(fleet, now) || "Turtle Gambit";
}

/** Whose work it is that hasn't started, beside what it is. */
export function plannedName({ turtle }: Pick<Preview, "turtle">): string {
  return turtle === null ? "Goal" : nameOf({ id: turtle });
}

/** What each button for an answer says, and what comes of it. */
export const VERDICTS: Record<Verdict, readonly [says: string, then: string]> =
  {
    accept: ["Accept", "The agent starts it once it can"],
    decline: ["Decline", "It goes off the map"],
    retry: ["Retry", "The agent changes it and shows it again"],
  };

const SAID: Record<Verdict, string> = {
  accept: "Accepted",
  decline: "Declined",
  retry: "Retry sent",
};

/** For work that has taken the place of what the page showed before. */
export const REPLACED = "New, in place of the last one";

/** For work whose row stays for as long as the pointer is there. */
export const GONE = "It's off this list now";

/** For a note to work that went off the map, such as when the control server restarts. */
export const UNSENT =
  "it went off the map before your note was sent. The note is back once the agent shows it again";

/** What has been answered about some work so far, or nothing. */
export function saidOf(answers: readonly Answer[]): string {
  if (answers.length === 0) return "";
  const verdict = answers.find(({ verdict }) => verdict)?.verdict;
  const said = verdict ? SAID[verdict] : "Note sent";
  const isHeard = answers.every(({ heard }) => heard);
  return `${said}, ${readOf(isHeard)}`;
}

/** Whether an agent knows by now what somebody sent from the page. */
export function readOf(isHeard: boolean): string {
  return isHeard ? "the agent has read it" : "waiting for the agent";
}

/** For a request that got lost on its way. */
export const LOST_REQUEST = "The request didn't get through. Try again";

/** What to do about an answer that got lost on its way, or why it was refused. */
export function lostAnswer(
  preview: Pick<Preview, "turtle">,
  refusal?: string,
): string {
  const why = refusal ?? "the answer didn't get through. Try again";
  return `${plannedName(preview)}: ${why}`;
}

/**
 * The most pressing thing about a turtle. With the share of its job that's done,
 * from 0 to 1, it also says how far that is.
 */
export function statusOf(
  turtle: Turtle,
  now: Date,
  shareDone?: number,
): Status {
  const { online, lastSeen, stopped, parked, job, idleSince } = turtle;
  const trouble = (brief: string, full = brief) => {
    return { brief, full, isTrouble: true };
  };
  const calm = (brief: string, full = brief) => {
    return { brief, full, isTrouble: false };
  };
  if (!online) {
    return trouble("Offline", `Offline since ${timeOf(lastSeen, now)}`);
  }
  if (job?.state === "failed") return trouble("Needs help");
  if (needsFuel(turtle)) return trouble("Needs fuel");
  if (job?.state === "running") {
    const share = percentOf(shareDone);
    const work = [calledBy(job), share].filter(Boolean).join(" ");
    return stopped ? calm("Stopped", `Stopped in ${work}`) : calm("", work);
  }
  if (stopped) return calm("Stopped");
  if (parked) return calm("Idle", "Idle until you resume it");
  return calm(
    "Idle",
    idleSince ? `Idle since ${timeOf(idleSince, now)}` : "Idle",
  );
}

/** A script with what it works on, such as "build house". */
export function calledBy(job: Pick<Job, "script" | "arguments">): string {
  return [job.script, aboutOf(job)].filter(Boolean).join(" ");
}

/**
 * What a job works on, as far as what it was started with tells that: the name
 * of a plan, an item, or a mine, or else a place or a height.
 */
export function aboutOf({
  arguments: given,
}: Pick<Job, "arguments">): string | undefined {
  const name = Object.values(given).find((value) => typeof value === "string");
  if (name) return name.includes(":") ? nameFromId(name) : name;
  const { x, y, z } = given;
  if (typeof y !== "number") return undefined;
  return x === undefined ? `y ${y}` : `${x} ${y} ${z}`;
}

const CONTROLS: Record<Control, string> = { stop: "Stop", resume: "Resume" };

export function labelOf(control: Control, turtle: Turtle): string {
  return `${CONTROLS[control]} ${nameOf(turtle)}`;
}

/** What the turtle does after that, if there's something to say. */
export function effectOf(control: Control, { job, parked }: Turtle): string {
  if (control === "stop") return "It waits until you resume it";
  if (job?.state === "running") return `It carries on with ${job.script}`;
  return parked ? "Goals give it jobs again" : "";
}

/** What to do once the control server hasn't done what a button asked for. */
export function failureOf(control: Control, { id }: Turtle): string {
  return `${CONTROLS[control]} failed. Run turtles ${control} ${id}`;
}

/** How a job ended, if it ended badly. */
export function endOf({ script, state, problem }: Job): string | undefined {
  if (state === "running") return undefined;
  const end = `${script} ${state === "failed" ? "failed" : "was cut off"}`;
  return problem ? `${end}: ${problem}` : end;
}

/** What comes after that, if it isn't up to whoever started the job. */
export function nextAfter({ state }: Job): string | undefined {
  if (state === "failed") return "Fix that, then press Resume";
  if (state === "waiting") return "It carries on once it's back";
  return undefined;
}

export function needsFuel({ position, home, fuel }: Turtle): boolean {
  return fuel === 0 || (home !== null && fuel < movesBetween(position, home));
}

export function fuelOf({ position, home, fuel }: Turtle): string {
  const moves = counted(fuel, "move");
  if (!home) return moves;
  const movesHome = movesBetween(position, home);
  if (movesHome === 0) return `${moves}, at home`;
  return `${moves}, ${movesHome.toLocaleString()} to get home`;
}

export function inWords({ moves, dug, placed }: Totals): string {
  const done = [
    moves > 0 && counted(moves, "move"),
    dug > 0 && `${counted(dug, "block")} dug`,
    placed > 0 && `${counted(placed, "block")} placed`,
  ].filter((words) => words !== false);
  return done.join(", ");
}

const CLOCK = new Intl.DateTimeFormat([], { timeStyle: "short" });

/** The time without AM or PM, which is short enough to stand before a line. */
export function clockOf(moment: Date): string {
  return CLOCK.formatToParts(moment)
    .filter(({ type }) => type !== "dayPeriod")
    .map(({ value }) => value)
    .join("")
    .trim();
}

export function dayOf(moment: Date): string {
  return moment.toLocaleDateString([], { month: "short", day: "numeric" });
}

/** Rounded down, since 100% would say that nothing is left. */
function percentOf(share: number | undefined): string | undefined {
  return share === undefined ? undefined : `${Math.floor(share * 100)}%`;
}

function counted(count: number, thing: string): string {
  return `${count.toLocaleString()} ${thing}${count === 1 ? "" : "s"}`;
}

function timeOf(moment: Date, now: Date): string {
  const isToday = moment.toDateString() === now.toDateString();
  return isToday
    ? moment.toLocaleTimeString([], { timeStyle: "short" })
    : dayOf(moment);
}
