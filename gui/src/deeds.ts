import type { Command } from "./turtle.ts";

export type Deed = { text: string; failed: boolean };

/** Deeds a turtle did in the same order, so many times in a row. */
export type Round = { deeds: readonly Deed[]; times: number };

export type Totals = { moves: number; dug: number; placed: number };

const LOOKS = new Set(["inspect", "inspectUp", "inspectDown"]);
const COUNTS_AS: Partial<Record<string, keyof Totals>> = {
  forward: "moves",
  back: "moves",
  up: "moves",
  down: "moves",
  dig: "dug",
  digUp: "dug",
  digDown: "dug",
  place: "placed",
  placeUp: "placed",
  placeDown: "placed",
};
const LONGEST_ROUND = 4;
const ROUNDS_KEPT = 50;

/**
 * What a turtle has done, with repeats counted, so that a tunnel is one line.
 * Looking around is left out, since what the turtle saw is shown on its own.
 */
export class Deeds {
  readonly totals: Totals = { moves: 0, dug: 0, placed: 0 };
  private readonly oldestFirst: Round[] = [];
  private repeated = 0;

  add(command: Command): void {
    const total = COUNTS_AS[command.action];
    if (total && command.returned?.[0] === true) this.totals[total]++;
    if (!LOOKS.has(command.action)) this.addDeed(deedOf(command));
  }

  newestFirst(most: number): Round[] {
    return this.oldestFirst.slice(-most).reverse();
  }

  /** The place in the newest round of the last thing the turtle did. */
  get latest(): number {
    const length = this.oldestFirst.at(-1)?.deeds.length ?? 0;
    return this.repeated === 0 ? length - 1 : this.repeated - 1;
  }

  private addDeed(deed: Deed): void {
    const newest = this.oldestFirst.at(-1);
    if (newest?.deeds[this.repeated]?.text === deed.text) {
      this.repeated++;
      if (this.repeated === newest.deeds.length) {
        newest.times++;
        this.repeated = 0;
      }
    } else if (newest && this.repeated > 0) {
      const brokenOff = newest.deeds.slice(0, this.repeated);
      this.oldestFirst.push(...brokenOff.map(once));
      this.repeated = 0;
      this.addDeed(deed);
    } else {
      this.oldestFirst.push(once(deed));
      this.joinRepeats();
      this.oldestFirst.splice(0, this.oldestFirst.length - ROUNDS_KEPT);
    }
  }

  private joinRepeats(): void {
    for (let length = 2; length <= LONGEST_ROUND; length++) {
      const rounds = this.oldestFirst.slice(-2 * length);
      const deeds = rounds.filter(isSingle).flatMap((round) => round.deeds);
      if (deeds.length < 2 * length) return;

      const second = deeds.slice(length);
      if (second.every((deed, i) => deed.text === deeds[i]?.text)) {
        this.oldestFirst.splice(-2 * length, 2 * length, {
          deeds: second,
          times: 2,
        });
        return;
      }
    }
  }
}

function once(deed: Deed): Round {
  return { deeds: [deed], times: 1 };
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
  const answer = first === true ? returned.slice(1) : returned;
  return { outcome: answer.map(shown).join(" "), failed: false };
}

function shown(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}
