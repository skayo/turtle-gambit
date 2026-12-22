import { make, refresh } from "./elements.ts";
import {
  aboutStock,
  type Build,
  changedOf,
  type Held,
  heldIn,
  inStacks,
  noneOf,
  type Storage,
  shortCount,
  signed,
} from "./stock.ts";
import type { Textures } from "./textures.ts";
import type { Tooltip } from "./tooltip.ts";
import { clockOf } from "./words.ts";

const BETWEEN_LOOKS_MS = 5000;
const HALF_A_DAY_MS = 12 * 3_600_000;
const NOT_COUNTED = "No turtle has counted the storage yet";
const ALL = "all";
const CHANGES = "changes";

/**
 * What the storage holds, on a screen like a chest's, with a search. Its tabs
 * show everything, what came and went since somebody was here last, and what
 * each build on the map still takes.
 */
export class StorageWindow {
  /** What came and went is counted from here. */
  since = new Date(Date.now() - HALF_A_DAY_MS);
  private readonly element: HTMLElement;
  private readonly search: HTMLInputElement;
  private readonly textures: Textures;
  private readonly tooltip: Tooltip;
  private readonly load: (since: Date) => Promise<Storage>;
  private storage: Storage = { now: null, before: null, builds: [] };
  /** The tab that's open, where a build goes by its ID. */
  private tab = ALL;
  private nextLook: number | undefined;

  constructor(
    element: HTMLElement,
    textures: Textures,
    tooltip: Tooltip,
    load: (since: Date) => Promise<Storage>,
  ) {
    this.element = element;
    this.textures = textures;
    this.tooltip = tooltip;
    this.load = load;
    this.search = this.part("input") as HTMLInputElement;
    this.search.addEventListener("input", () => this.draw());
    // Not on each button, since `refresh` swaps those.
    this.part(".tabs").addEventListener("click", ({ target }) => {
      const { tab } = (target as HTMLElement).dataset;
      if (!tab) return;
      this.tab = tab;
      this.draw();
    });
  }

  open(): void {
    this.search.focus();
    this.search.select();
    this.look();
  }

  /** Asks what is there now, and again for as long as the screen is open. */
  private async look(): Promise<void> {
    clearTimeout(this.nextLook);
    try {
      this.storage = await this.load(this.since);
    } catch {} // the corner says already that the control server is gone
    if (this.element.inert) return;
    this.draw();
    this.nextLook = window.setTimeout(() => this.look(), BETWEEN_LOOKS_MS);
  }

  private draw(): void {
    const { now, builds } = this.storage;
    const build = builds.find(({ id }) => id === this.tab);
    if (!build && this.tab !== CHANGES) this.tab = ALL; // it can be done by now
    this.part(".about").textContent = now ? aboutStock(now) : NOT_COUNTED;
    refresh(this.part(".tabs"), this.tabs());
    const slots = build ? [] : this.slots();
    const takes = build ? this.takes(build) : [];
    refresh(this.part(".grid"), slots);
    refresh(this.part(".takes"), takes);
    const isEmpty = now && slots.length + takes.length === 0;
    const since = this.tab === CHANGES ? this.start : undefined;
    const none = isEmpty ? noneOf(this.search.value.trim(), since) : "";
    this.part(".none").textContent = none;
    this.tooltip.refresh();
  }

  private tabs(): HTMLElement[] {
    const { builds } = this.storage;
    const all = [
      { id: ALL, name: "Everything" },
      { id: CHANGES, name: `Changes since ${this.start}` },
      ...builds.map(({ id, name }) => ({ id, name: `For ${name}` })),
    ];
    return all.map(({ id, name }) => {
      const tab = make("button", "", name);
      tab.dataset.tab = id;
      tab.ariaPressed = `${id === this.tab}`;
      return tab;
    });
  }

  /** The time of the first count ever, if somebody was here last before that. */
  private get start(): string {
    const first = this.storage.before?.counted;
    return clockOf(first && first > this.since ? first : this.since);
  }

  private slots(): HTMLElement[] {
    const { now, before } = this.storage;
    const all = now ? heldIn(now, before) : [];
    const showsChanges = this.tab === CHANGES;
    const shown = showsChanges
      ? changedOf(all)
      : all.filter(({ count }) => count > 0);
    const found = shown.filter(({ id }) => this.isAskedFor(id));
    return found.map((held) => this.slot(held, showsChanges));
  }

  private slot({ id, count, change }: Held, showsChange: boolean): HTMLElement {
    const told = showsChange ? signed(change, true) : shortCount(count);
    const direction = change > 0 ? "count more" : "count less";
    const slot = this.pictured(make("li", ""), id);
    slot.append(make("span", showsChange ? direction : "count", told));
    const since = change && `${signed(change)} since ${this.start}`;
    const lines = [this.textures.nameOf(id), inStacks(count), since, id];
    slot.dataset.tooltip = lines.filter(Boolean).join("\n");
    return slot;
  }

  /** What to bring comes first, since the turtles do the rest. */
  private takes({ needed, toGather }: Build): HTMLElement[] {
    const title = (words: string) => make("h3", "", words);
    const left = Object.keys(toGather).length > 0;
    const [gathered, all] = [this.rows(toGather), this.rows(needed)];
    const isFound = gathered.length + all.length > 0;
    if (this.search.value.trim() && !isFound) return [];
    return [
      title(left ? "Left to gather" : "Turtles have or make all it takes"),
      ...gathered,
      title("It takes"),
      ...all,
    ];
  }

  private rows(items: Build["needed"]): HTMLElement[] {
    const { now } = this.storage;
    return Object.entries(items)
      .filter(([id]) => this.isAskedFor(id))
      .sort(([, a], [, b]) => b - a)
      .map(([id, count]) => {
        const has = now?.counts[id] ?? 0;
        const row = make(
          "div",
          "row",
          this.pictured(make("span", "slot"), id),
          make("span", "", this.textures.nameOf(id)),
          make("span", "", inStacks(count)),
          make("span", has < count ? "short" : "", `has ${has}`),
        );
        row.dataset.tooltip = `${this.textures.nameOf(id)}\n${id}`;
        return row;
      });
  }

  private pictured(element: HTMLElement, id: string): HTMLElement {
    element.classList.add("pictured");
    element.style.setProperty("--icon", this.textures.iconOf(id));
    return element;
  }

  private isAskedFor(id: string): boolean {
    const asked = this.search.value.trim().toLowerCase();
    const names = `${this.textures.nameOf(id)}\n${id}`.toLowerCase();
    return names.includes(asked);
  }

  private part(selector: string): HTMLElement {
    return this.element.querySelector(selector) as HTMLElement;
  }
}
