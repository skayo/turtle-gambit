import { DeedList } from "./deed-list.ts";
import type { Deeds } from "./deeds.ts";
import { make, refresh } from "./elements.ts";
import { HELD_MS, HeldSights } from "./held-sights.ts";
import type { SeenWorld } from "./seen-world.ts";
import { around, findsAmong, type Side } from "./sides.ts";
import type { Textures } from "./textures.ts";
import { Tooltip } from "./tooltip.ts";
import type { Stack, Turtle } from "./turtle.ts";
import {
  endOf,
  fuelOf,
  inWords,
  nameOf,
  needsFuel,
  statusOf,
  stopOf,
} from "./words.ts";
import { plus } from "./world.ts";

type Known = { turtle: Turtle; seen: SeenWorld; deeds: Deeds };

/**
 * Everything known about one turtle, on the screen that opens in the game when
 * a player right clicks it. It draws only while open.
 */
export class TurtlePanel {
  private readonly panel: HTMLElement;
  private readonly textures: Textures;
  private readonly onStop: (id: number) => Promise<void>;
  private readonly onToggle: (isOpen: boolean) => void;
  private readonly tooltip: Tooltip;
  private readonly sights = new HeldSights();
  private readonly did: DeedList;
  private known: Known | undefined;
  private hasStopFailed = false;
  private frameRequested = false;
  private nextDraw: number | undefined;

  constructor(
    panel: HTMLElement,
    tooltip: HTMLElement,
    textures: Textures,
    onStop: (id: number) => Promise<void>,
    onToggle: (isOpen: boolean) => void,
  ) {
    this.panel = panel;
    this.tooltip = new Tooltip(tooltip);
    this.textures = textures;
    this.onStop = onStop;
    this.onToggle = onToggle;
    this.did = new DeedList(this.part(".did"));
    this.part(".stop").addEventListener("click", () => this.stop());
    this.part(".close").addEventListener("click", () => this.toggle());
    document.addEventListener("keydown", ({ key }) => {
      if (key === "Escape" && this.isOpen) this.toggle();
    });
  }

  show(known: Known): void {
    this.known = known;
    if (known.turtle.stopped) this.hasStopFailed = false;
    this.requestFrame();
  }

  toggle(): void {
    this.panel.inert = this.isOpen;
    this.hasStopFailed = false;
    this.sights.forget();
    this.did.follow();
    this.onToggle(this.isOpen);
    this.requestFrame();
  }

  /** The part of the page that the open panel covers, with the tab beside it. */
  get cover(): DOMRect | undefined {
    if (!this.isOpen) return undefined;
    const { left } = this.part(".stop").getBoundingClientRect();
    const { y, right, height } = this.panel.getBoundingClientRect();
    return new DOMRect(left, y, right - left, height);
  }

  private get isOpen(): boolean {
    return !this.panel.inert;
  }

  private async stop(): Promise<void> {
    if (!this.known) return;
    this.hasStopFailed = false;
    try {
      await this.onStop(this.known.turtle.id);
    } catch (problem) {
      console.error(problem);
      this.hasStopFailed = !this.known.turtle.stopped;
    }
    this.requestFrame();
  }

  private requestFrame(): void {
    if (this.frameRequested || !this.isOpen) return;
    this.frameRequested = true;
    requestAnimationFrame(() => {
      this.frameRequested = false;
      if (this.known) this.draw(this.known);
    });
  }

  private draw({ turtle, seen, deeds }: Known): void {
    const { position, facing, slots, selectedSlot, upgrades, totals } = turtle;
    const { job, stopped } = turtle;
    const { x, y, z } = position;
    const { full, isTrouble } = statusOf(turtle, new Date());
    this.part("h2").textContent = nameOf(turtle);
    this.part(".status").textContent = full;
    this.part("header").classList.toggle("trouble", isTrouble);
    const stop = stopOf(turtle, this.hasStopFailed);
    const button = this.part(".stop");
    button.ariaLabel = `Stop ${nameOf(turtle)}`;
    button.ariaPressed = String(stopped);
    button.dataset.tooltip = `${button.ariaLabel}\n${stop}`;
    const end = job && endOf(job);
    const isFailed = job?.state === "failed";
    const done = inWords(totals);
    const facts = [
      end && row("Why", make("dd", isFailed ? "why bad" : "why", end)),
      stopped && row("Stop", make("dd", "", stop)),
      this.hasStopFailed && row("Stop", make("dd", "bad", stop)),
      row("At", make("dd", "", `${x} ${y} ${z}, facing ${facing}`)),
      row("Fuel", make("dd", needsFuel(turtle) ? "bad" : "", fuelOf(turtle))),
      done && row("Did", make("dd", "", done)),
    ];
    refresh(
      this.part(".facts"),
      facts.filter((fact) => !!fact),
    );
    this.did.show(deeds);

    const now = performance.now();
    const sides = around(turtle).map(([name, toward]) => {
      const sight = seen.blockAt(plus(position, toward));
      return { name, sight: this.sights.on(toward, sight, now) };
    });
    const turtlePicture = this.textures.iconOfTurtle(turtle);
    this.part(".sees").style.setProperty("--turtle", turtlePicture);
    refresh(
      this.part(".sides"),
      sides.map((side) => this.side(side)),
    );
    refresh(
      this.part(".finds"),
      findsAmong(sides).map((id) => make("p", "", this.textures.nameOf(id))),
    );
    clearTimeout(this.nextDraw);
    if (this.sights.isHolding) {
      this.nextDraw = window.setTimeout(() => this.requestFrame(), HELD_MS);
    }

    refresh(
      this.part(".holds"),
      slots.map((stack, i) => this.slot(stack, i + 1 === selectedSlot)),
    );
    refresh(
      this.part(".tools"),
      [upgrades.left, upgrades.right].map((name) =>
        this.slot(name ? { name, count: 1 } : null),
      ),
    );
    this.tooltip.refresh();
  }

  private side({ name, sight }: Side): HTMLElement {
    const empty = sight === null ? "nothing" : "not seen yet";
    const words = sight ? this.textures.nameOf(sight.name) : empty;
    const told = make("span", "name", `${name}: ${words}`);
    const slot = make("li", name.toLowerCase(), told);
    if (sight) return this.pictured(slot, sight.name, name);
    if (sight === undefined) {
      slot.classList.add("unseen");
      slot.dataset.tooltip = `Not seen yet\n${name}`;
    }
    return slot;
  }

  private slot(stack: Stack | null, isSelected = false): HTMLElement {
    const slot = make("li", isSelected ? "selected" : "");
    if (!stack) return slot;
    slot.append(make("span", "name", this.textures.nameOf(stack.name)));
    if (stack.count > 1) slot.append(make("span", "count", `${stack.count}`));
    return this.pictured(slot, stack.name);
  }

  private pictured(
    element: HTMLElement,
    id: string,
    ...notes: string[]
  ): HTMLElement {
    element.classList.add("pictured");
    element.style.setProperty("--icon", this.textures.iconOf(id));
    const lines = [this.textures.nameOf(id), ...notes, id];
    element.dataset.tooltip = lines.join("\n");
    return element;
  }

  private part(selector: string): HTMLElement {
    return this.panel.querySelector(selector) as HTMLElement;
  }
}

function row(label: string, value: HTMLElement): HTMLElement {
  return make("div", "", make("dt", "", label), value);
}
