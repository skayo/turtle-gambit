import type { Command } from "./turtle.ts";

export type Deed = { text: string; failed: boolean };

/** Deeds a turtle did in the same order, so many times in a row. */
export type Round = { since: Date; deeds: readonly Deed[]; times: number };

const LOOKS = new Set(["inspect", "inspectUp", "inspectDown"]);
const LONGEST_ROUND = 4;
const ROUNDS_KEPT = 2000;
const LONGEST_ANSWER = 60;

/**
 * What a turtle has done, with repeats counted, so that a tunnel is one line.
 * Looking around is left out, since what the turtle saw is shown on its own.
 */
export class Deeds {
  private readonly kept: Round[] = [];
  /** The newest round's first deeds, done once more but not yet all of them. */
  private begunAgain: Round[] = [];

  add(command: Command): void {
    if (LOOKS.has(command.action)) return;
    this.addDeed(deedOf(command), command.sent);
  }

  /** Oldest first. A round that has changed is a new object. */
  get rounds(): readonly Round[] {
    return this.kept;
  }

  /** The place in the newest round of the last thing the turtle did. */
  get latest(): number {
    const length = this.kept.at(-1)?.deeds.length ?? 0;
    return (this.begunAgain.length || length) - 1;
  }

  private addDeed(deed: Deed, since: Date): void {
    const newest = this.kept.at(-1);
    if (newest?.deeds[this.begunAgain.length]?.text === deed.text) {
      this.begunAgain.push(once(deed, since));
      if (this.begunAgain.length === newest.deeds.length) {
        this.kept.splice(-1, 1, { ...newest, times: newest.times + 1 });
        this.begunAgain = [];
      }
    } else if (this.begunAgain.length > 0) {
      this.kept.push(...this.begunAgain);
      this.begunAgain = [];
      this.addDeed(deed, since);
    } else {
      this.kept.push(once(deed, since));
      this.joinRepeats();
      this.kept.splice(0, this.kept.length - ROUNDS_KEPT);
    }
  }

  private joinRepeats(): void {
    for (let length = 2; length <= LONGEST_ROUND; length++) {
      const rounds = this.kept.slice(-2 * length);
      const [oldest] = rounds;
      const deeds = rounds.filter(isSingle).flatMap((round) => round.deeds);
      if (!oldest || deeds.length < 2 * length) return;

      const second = deeds.slice(length);
      if (second.every((deed, i) => deed.text === deeds[i]?.text)) {
        this.kept.splice(-2 * length, 2 * length, {
          since: oldest.since,
          deeds: second,
          times: 2,
        });
        return;
      }
    }
  }
}

/**
 * Rounds sorted into lines. One of several deeds and one that failed each stand
 * alone, and what came between two of those shares a line.
 */
export function inLines(rounds: readonly Round[]): Round[][] {
  const standsAlone = (round?: Round) =>
    round?.deeds.length !== 1 || round.deeds[0]?.failed;
  const lines: Round[][] = [];
  for (const round of rounds) {
    const line = lines.at(-1);
    if (!line || standsAlone(line[0]) || standsAlone(round)) {
      lines.push([round]);
    } else line.push(round);
  }
  return lines;
}

function once(deed: Deed, since: Date): Round {
  return { since, deeds: [deed], times: 1 };
}

function isSingle({ deeds, times }: Round): boolean {
  return deeds.length === 1 && times === 1;
}

function deedOf(command: Command): Deed {
  const action = [command.action, ...command.arguments.map(shown)].join(" ");
  const { outcome, failed } = outcomeOf(command);
  return { text: outcome ? `${action}: ${outcome}` : action, failed };
}

function outcomeOf({ returned, failure }: Command) {
  if (failure !== null) return { outcome: failure, failed: true };
  if (returned === null) return { outcome: "no answer yet", failed: false };

  const [first, second] = returned;
  // Turtle functions report a failure as false and a reason. A false alone is
  // the answer to a question, as from detect.
  if (first === false && typeof second === "string") {
    return { outcome: second, failed: true };
  }
  const answer = (first === true ? returned.slice(1) : returned)
    .map(shown)
    .join(" ");
  const isLong = answer.length > LONGEST_ANSWER;
  const outcome = isLong ? `${answer.slice(0, LONGEST_ANSWER)}...` : answer;
  return { outcome, failed: false };
}

function shown(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}
