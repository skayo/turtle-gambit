import { make } from "./elements.ts";
import { type News, summaryOf } from "./news.ts";
import type { Textures } from "./textures.ts";
import { clockOf, dayOf } from "./words.ts";

/** As long as the game shows a line, and longer for what sums up a night. */
const LINE_MS = 10_000;
const SUMMARY_MS = 40_000;

/**
 * The news in the corner where the game has its chat. Each line passes by
 * itself, and the whole day is there once it's opened.
 */
export class Chat {
  private readonly lines: HTMLElement;
  private readonly textures: Pick<Textures, "withNames">;
  private readonly onPick: (turtle: number) => void;
  private readonly troubles: () => string;
  private news: News[] = [];
  private lastLine: HTMLElement | undefined;
  private awaySince: Date | undefined;

  constructor(
    element: HTMLElement,
    textures: Pick<Textures, "withNames">,
    onPick: (turtle: number) => void,
    troubles: () => string,
  ) {
    this.lines = element.querySelector("ol") as HTMLElement;
    this.textures = textures;
    this.onPick = onPick;
    this.troubles = troubles;
  }

  /** All that is known follows, since the page heard nothing for a while. */
  startAnew(): void {
    this.news = [];
    this.lines.replaceChildren();
  }

  /** Takes in what happened. Only what is new passes by. */
  hear(news: readonly News[], areNew: boolean): void {
    for (const one of news) {
      if (one.words === this.news.at(-1)?.words) this.lastLine?.remove();
      this.news.push(one);
      this.add(one, areNew);
    }
    if (!areNew && this.awaySince) this.sumUp(this.awaySince);
    this.scrollDown();
  }

  /** Marks where somebody left, and says how much has happened since. */
  sumUp(awaySince: Date): void {
    this.awaySince = awaySince;
    const summary = summaryOf(this.news, awaySince, this.troubles());
    if (!summary) return; // also while the news aren't there yet
    this.awaySince = undefined;
    this.lines.querySelector(".left-here")?.remove();
    const mark = make("li", "left-here old", `Since ${clockOf(awaySince)}`);
    const first = [...this.lines.children].find(
      (line) => Number((line as HTMLElement).dataset.at) > awaySince.getTime(),
    );
    this.lines.insertBefore(mark, first ?? null);
    this.pass(make("li", "summary", summary), SUMMARY_MS);
  }

  scrollDown(): void {
    this.lines.scrollTop = this.lines.scrollHeight;
  }

  private add({ at, words, isTrouble, turtle }: News, isNew: boolean): void {
    const time = make("time", "", clockOf(at));
    time.title = dayOf(at);
    const line = make("li", isTrouble ? "trouble" : "");
    line.dataset.at = `${at.getTime()}`;
    this.lastLine = line;
    const times = this.timesInARow();
    const told =
      this.textures.withNames(words) + (times > 1 ? ` (x${times})` : "");
    if (turtle === undefined) {
      line.append(time, told);
    } else {
      const button = make("button", "about-turtle", time, told);
      button.addEventListener("click", () => this.onPick(turtle));
      line.append(button);
    }
    if (isNew) {
      this.pass(line, LINE_MS);
    } else {
      line.classList.add("old");
      this.lines.append(line);
    }
  }

  /** How often the last news came without any other between, which is one line. */
  private timesInARow(): number {
    const { news } = this;
    const last = news.at(-1)?.words;
    return news.length - 1 - news.findLastIndex(({ words }) => words !== last);
  }

  /** Shows a line for a while, and keeps it for whoever opens the chat. */
  private pass(line: HTMLElement, ms: number): void {
    this.lines.append(line);
    setTimeout(() => {
      if (line.matches(".summary")) line.remove();
      else line.classList.add("old");
    }, ms);
  }
}
