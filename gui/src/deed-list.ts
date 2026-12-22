import { type Deeds, inLines, type Round } from "./deeds.ts";
import { arrange, make, refresh } from "./elements.ts";
import { clockOf, dayOf } from "./words.ts";

const MINUTE_MS = 60_000;
const NO_BREAK_SPACE = "\u00a0";

type Minute = {
  element: HTMLElement;
  lines: HTMLElement;
  rounds: readonly Round[];
};

/**
 * What a turtle has done, oldest first, under the minute it began each thing in.
 * The newest stays in view until someone scrolls back, and then the list holds
 * still, as the game's chat does.
 */
export class DeedList {
  private readonly view: HTMLElement;
  private readonly list = make("ol", "");
  private minutes = new Map<number, Minute>();
  private isFollowing = true;

  constructor(view: HTMLElement) {
    this.view = view;
    // So that a click on it has the arrow keys scroll it, and not turn the map.
    view.tabIndex = 0;
    view.append(this.list);
    view.addEventListener("scroll", () => {
      const { scrollHeight, clientHeight, scrollTop } = view;
      this.isFollowing = scrollHeight - clientHeight - scrollTop <= 1;
    });
    view.addEventListener("scrollend", () => {
      if (!this.isFollowing) this.alignRows();
    });
  }

  /** Goes back to the newest line the next time the list is drawn. */
  follow(): void {
    this.isFollowing = true;
  }

  show(deeds: Deeds): void {
    const minutes = new Map<number, Minute>();
    for (const [start, rounds] of Map.groupBy(deeds.rounds, minuteOf)) {
      const minute = this.minutes.get(start) ?? makeMinute(start);
      if (!isSame(rounds, minute.rounds)) {
        refresh(minute.lines, inLines(rounds).map(makeLine));
        minute.rounds = rounds;
      }
      minutes.set(start, minute);
    }
    this.minutes = minutes;
    arrange(
      this.list,
      [...minutes.values()].map(({ element }) => element),
    );
    this.nameDays();
    this.markLatest(deeds);
    this.keepUp();
  }

  /** Has the newest line in view again after the list changed its size. */
  keepUp(): void {
    if (this.isFollowing) this.view.scrollTop = this.view.scrollHeight;
  }

  // Like a terminal, so that a time is level with the row beside it.
  private alignRows(): void {
    const row = Number.parseFloat(getComputedStyle(this.view).lineHeight);
    this.view.scrollTop = Math.round(this.view.scrollTop / row) * row;
  }

  /** Puts the day over the first minute of each, unless that day is today. */
  private nameDays(): void {
    let before = new Date().toDateString();
    for (const [start, { element }] of this.minutes) {
      const day = new Date(start).toDateString();
      if (day === before) delete element.dataset.day;
      else element.dataset.day = dayOf(new Date(start));
      before = day;
    }
  }

  private markLatest({ rounds, latest }: Deeds): void {
    this.list.querySelector(".latest")?.classList.remove("latest");
    const shown = [...this.list.querySelectorAll(".minute:last-child span")];
    const newest = shown.slice(-(rounds.at(-1)?.deeds.length ?? 0));
    newest[latest]?.classList.add("latest");
  }
}

/** When the minute that a round began in started. */
function minuteOf({ since }: Round): number {
  return since.getTime() - (since.getTime() % MINUTE_MS);
}

function isSame(some: readonly Round[], others: readonly Round[]): boolean {
  return (
    some.length === others.length &&
    some.every((round, i) => round === others[i])
  );
}

function makeMinute(start: number): Minute {
  const lines = make("ol", "");
  const time = make("time", "", clockOf(new Date(start)));
  return { element: make("li", "minute", time, lines), lines, rounds: [] };
}

function makeLine(rounds: readonly Round[]): HTMLElement {
  const line = make("li", "");
  rounds.forEach(({ deeds, times }, i) => {
    if (i > 0) line.append(", ");
    if (deeds.length > 1) line.append("(");
    deeds.forEach(({ text, failed }, j) => {
      if (j > 0) line.append(", ");
      line.append(make("span", failed ? "bad" : "", text));
    });
    if (deeds.length > 1) line.append(")");
    if (times > 1) line.append(`${NO_BREAK_SPACE}x${times}`);
  });
  return line;
}
