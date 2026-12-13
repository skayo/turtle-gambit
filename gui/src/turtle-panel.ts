import type { Deeds, Round } from "./deeds.ts";
import { HELD_MS, HeldSights } from "./held-sights.ts";
import type { SeenWorld, Sight } from "./seen-world.ts";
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
} from "./words.ts";
import { AHEAD, DOWN, plus, turnedRight, UP } from "./world.ts";

const ROUNDS_SHOWN = 8;

type Known = { turtle: Turtle; seen: SeenWorld; deeds: Deeds };

/**
 * Everything known about one turtle, on the screen that opens in the game when
 * a player right clicks it. It draws only while open.
 */
export class TurtlePanel {
  private readonly panel: HTMLElement;
  private readonly textures: Textures;
  private readonly onToggle: (isOpen: boolean) => void;
  private readonly tooltip: Tooltip;
  private readonly sights = new HeldSights();
  private known: Known | undefined;
  private frameRequested = false;
  private nextDraw: number | undefined;

  constructor(
    panel: HTMLElement,
    tooltip: HTMLElement,
    textures: Textures,
    onToggle: (isOpen: boolean) => void,
  ) {
    this.panel = panel;
    this.tooltip = new Tooltip(tooltip);
    this.textures = textures;
    this.onToggle = onToggle;
    this.part(".close").addEventListener("click", () => this.toggle());
    document.addEventListener("keydown", ({ key }) => {
      if (key === "Escape" && this.isOpen) this.toggle();
    });
  }

  show(known: Known): void {
    this.known = known;
    this.requestFrame();
  }

  toggle(): void {
    this.panel.inert = this.isOpen;
    this.sights.forget();
    this.onToggle(this.isOpen);
    this.requestFrame();
  }

  /** The part of the page that the open panel covers. */
  get cover(): DOMRect | undefined {
    return this.isOpen ? this.panel.getBoundingClientRect() : undefined;
  }

  private get isOpen(): boolean {
    return !this.panel.inert;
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
    const { position, facing, slots, selectedSlot, upgrades, totals, job } =
      turtle;
    const { x, y, z } = position;
    const { full, isTrouble } = statusOf(turtle, new Date());
    this.part("h2").textContent = nameOf(turtle);
    this.part(".status").textContent = full;
    this.part("header").classList.toggle("trouble", isTrouble);
    const end = job && endOf(job);
    const isFailed = job?.state === "failed";
    refresh(this.part(".facts"), [
      ...(end
        ? [row("Why", make("dd", isFailed ? "why bad" : "why", end))]
        : []),
      row("At", make("dd", "", `${x} ${y} ${z}, facing ${facing}`)),
      row("Fuel", make("dd", needsFuel(turtle) ? "bad" : "", fuelOf(turtle))),
      row("Did", make("dd", "", inWords(totals))),
    ]);

    const newestFirst = deeds
      .newestFirst(ROUNDS_SHOWN)
      .map((round, i) => line(round, i === 0 ? deeds.latest : undefined));
    refresh(this.part(".did"), newestFirst.reverse());

    const around = {
      Ahead: AHEAD[facing],
      Above: UP,
      Below: DOWN,
      Left: AHEAD[turnedRight(facing, 3)],
      Right: AHEAD[turnedRight(facing, 1)],
      Behind: AHEAD[turnedRight(facing, 2)],
    };
    const now = performance.now();
    const turtlePicture = this.textures.iconOfTurtle(turtle);
    this.part(".sees").style.setProperty("--turtle", turtlePicture);
    refresh(
      this.part(".sees"),
      Object.entries(around).map(([direction, toward]) => {
        const sight = seen.blockAt(plus(position, toward));
        return this.side(direction, this.sights.on(toward, sight, now));
      }),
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

  private side(direction: string, sight: Sight): HTMLElement {
    const label = make("dt", "", direction);
    const side = direction.toLowerCase();
    if (!sight) {
      const why = sight === null ? "nothing" : "not seen";
      return make("div", `${side} empty`, label, make("dd", "", why));
    }
    const name = make("dd", "", this.textures.nameOf(sight.name));
    const block = make("div", side, label, name);
    return this.pictured(block, sight.name, direction);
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

function line({ deeds, times }: Round, latest?: number): HTMLElement {
  const item = make("li", "");
  deeds.forEach(({ text, failed }, i) => {
    const when = i === latest ? "latest" : "";
    if (i > 0) item.append(", ");
    item.append(make("span", failed ? `${when} bad` : when, text));
  });
  if (times > 1) item.append(` x${times}`);
  return item;
}

function make(
  tag: string,
  className: string,
  ...children: (Node | string)[]
): HTMLElement {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

// Only what changed is swapped in, so text stays selected while the turtle works.
function refresh(list: HTMLElement, fresh: readonly HTMLElement[]): void {
  fresh.forEach((element, i) => {
    const shown = list.children[i];
    if (!shown) list.append(element);
    else if (!shown.isEqualNode(element)) shown.replaceWith(element);
  });
  while (list.children.length > fresh.length) list.lastElementChild?.remove();
}
