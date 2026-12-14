import { make, refresh } from "./elements.ts";
import {
  aboutStock,
  changedOf,
  type Held,
  heldIn,
  inStacks,
  type Stock,
  shortCount,
  signed,
} from "./stock.ts";
import type { Textures } from "./textures.ts";
import type { Tooltip } from "./tooltip.ts";
import { clockOf } from "./words.ts";

const BETWEEN_LOOKS_MS = 5000;
const HALF_A_DAY_MS = 12 * 3_600_000;
const NOT_COUNTED = "No turtle has counted the storage yet";

export type Counts = { now: Stock | null; before: Stock | null };

/**
 * What the storage holds, on a screen like a chest's, with a search. It can also
 * show only what came and went since somebody was here last.
 */
export class StorageWindow {
  /** What came and went is counted from here. */
  since = new Date(Date.now() - HALF_A_DAY_MS);
  private readonly element: HTMLElement;
  private readonly search: HTMLInputElement;
  private readonly onlyChanges: HTMLElement;
  private readonly textures: Textures;
  private readonly tooltip: Tooltip;
  private readonly load: (since: Date) => Promise<Counts>;
  private counts: Counts = { now: null, before: null };
  private nextLook: number | undefined;

  constructor(
    element: HTMLElement,
    textures: Textures,
    tooltip: Tooltip,
    load: (since: Date) => Promise<Counts>,
  ) {
    this.element = element;
    this.textures = textures;
    this.tooltip = tooltip;
    this.load = load;
    this.search = this.part("input") as HTMLInputElement;
    this.onlyChanges = this.part(".only-changes");
    this.onlyChanges.ariaPressed = "false";
    this.search.addEventListener("input", () => this.draw());
    this.onlyChanges.addEventListener("click", () => {
      this.onlyChanges.ariaPressed = `${!this.showsChanges}`;
      this.draw();
    });
  }

  open(): void {
    this.search.focus();
    this.search.select();
    this.look();
  }

  private get showsChanges(): boolean {
    return this.onlyChanges.ariaPressed === "true";
  }

  /** The time of the first count ever, if somebody was here last before that. */
  private get start(): string {
    const { since, counts } = this;
    const first = counts.before?.counted;
    return clockOf(first && first > since ? first : since);
  }

  /** Asks what is there now, and again for as long as the screen is open. */
  private async look(): Promise<void> {
    clearTimeout(this.nextLook);
    try {
      this.counts = await this.load(this.since);
    } catch {} // the corner says already that the control server is gone
    if (this.element.inert) return;
    this.draw();
    this.nextLook = window.setTimeout(() => this.look(), BETWEEN_LOOKS_MS);
  }

  private draw(): void {
    const { now, before } = this.counts;
    const asked = this.search.value.trim().toLowerCase();
    const all = now ? heldIn(now, before) : [];
    const shown = this.showsChanges
      ? changedOf(all)
      : all.filter(({ count }) => count > 0);
    const found = shown.filter(({ id }) => this.isCalled(id, asked));
    this.onlyChanges.textContent = `Changes since ${this.start}`;
    this.part(".about").textContent = now ? aboutStock(now) : NOT_COUNTED;
    refresh(
      this.part("ol"),
      found.map((held) => this.slot(held)),
    );
    this.tooltip.refresh();
  }

  private isCalled(id: string, asked: string): boolean {
    const names = `${this.textures.nameOf(id)}\n${id}`.toLowerCase();
    return names.includes(asked);
  }

  private slot({ id, count, change }: Held): HTMLElement {
    const { textures, showsChanges } = this;
    const told = showsChanges ? signed(change, true) : shortCount(count);
    const grows = change > 0 ? "count more" : "count less";
    const slot = make(
      "li",
      "pictured",
      make("span", "name", textures.nameOf(id)),
      make("span", showsChanges ? grows : "count", told),
    );
    slot.style.setProperty("--icon", textures.iconOf(id));
    const since = change && `${signed(change)} since ${this.start}`;
    const lines = [textures.nameOf(id), inStacks(count), since, id];
    slot.dataset.tooltip = lines.filter(Boolean).join("\n");
    return slot;
  }

  private part(selector: string): HTMLElement {
    return this.element.querySelector(selector) as HTMLElement;
  }
}
