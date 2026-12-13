import type { Deeds, Round } from "./deeds.ts";
import { HELD_MS, HeldSights } from "./held-sights.ts";
import type { SeenWorld, Sight } from "./seen-world.ts";
import type { Textures } from "./textures.ts";
import type { Stack, Turtle } from "./turtle.ts";
import { canGetHome, fuelOf, inWords, statusOf, wayHomeOf } from "./words.ts";
import { AHEAD, DOWN, plus, turnedRight, UP } from "./world.ts";

const ROUNDS_SHOWN = 6;

type Known = { turtle: Turtle; seen: SeenWorld; deeds: Deeds };

/** Everything known about one turtle, in words. It draws only while open. */
export class TurtlePanel {
  private readonly panel: HTMLElement;
  private readonly textures: Textures;
  private readonly onToggle: (isOpen: boolean) => void;
  private readonly sights = new HeldSights();
  private known: Known | undefined;
  private frameRequested = false;
  private nextDraw: number | undefined;

  constructor(
    panel: HTMLElement,
    textures: Textures,
    onToggle: (isOpen: boolean) => void,
  ) {
    this.panel = panel;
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
    const { id, position, facing, slots, selectedSlot } = turtle;
    const { x, y, z } = position;
    this.part("h2").textContent = `Turtle ${id}`;
    this.part(".status").textContent = statusOf(turtle, new Date());

    const wayHome = wayHomeOf(turtle);
    refresh(this.part(".facts"), [
      row("At", make("dd", "", `${x} ${y} ${z}, facing ${facing}`)),
      ...(wayHome ? [row("Home", make("dd", "", wayHome))] : []),
      row("Fuel", make("dd", canGetHome(turtle) ? "" : "bad", fuelOf(turtle))),
    ]);

    const around = {
      Ahead: AHEAD[facing],
      Above: UP,
      Below: DOWN,
      Left: AHEAD[turnedRight(facing, 3)],
      Right: AHEAD[turnedRight(facing, 1)],
      Behind: AHEAD[turnedRight(facing, 2)],
    };
    const now = performance.now();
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

    this.part(".totals").textContent = inWords(deeds.totals);
    refresh(
      this.part(".did"),
      deeds
        .newestFirst(ROUNDS_SHOWN)
        .map((round, i) => line(round, i === 0 ? deeds.latest : undefined)),
    );
  }

  private side(direction: string, sight: Sight): HTMLElement {
    const label = make("dt", "", direction);
    const side = direction.toLowerCase();
    if (!sight) {
      const why = sight === null ? "nothing" : "not seen";
      return make("div", `${side} empty`, label, make("dd", "", why));
    }
    const name = make("dd", "", this.textures.nameOf(sight.name));
    return this.pictured(make("div", side, label, name), sight.name);
  }

  private slot(stack: Stack | null, isSelected: boolean): HTMLElement {
    const selected = isSelected ? "selected" : "";
    if (!stack) return make("li", selected);
    const count = make("span", "count", String(stack.count));
    const name = make("span", "name", this.textures.nameOf(stack.name));
    return this.pictured(make("li", selected, count, name), stack.name);
  }

  private pictured(element: HTMLElement, id: string): HTMLElement {
    element.classList.add("pictured");
    element.style.setProperty("--icon", this.textures.iconOf(id));
    element.title = `${this.textures.nameOf(id)}\n${id}`;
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
  const item = make(
    "li",
    "",
    make("span", "times", times > 1 ? `${times}×` : ""),
  );
  deeds.forEach(({ text, failed }, i) => {
    const when = i === latest ? "latest" : "";
    if (i > 0) item.append(", ");
    item.append(make("span", failed ? `${when} bad` : when, text));
  });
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

// Only what changed is swapped in, so text stays selected and a tooltip stays
// open while the turtle works.
function refresh(list: HTMLElement, fresh: readonly HTMLElement[]): void {
  fresh.forEach((element, i) => {
    const shown = list.children[i];
    if (!shown) list.append(element);
    else if (!shown.isEqualNode(element)) shown.replaceWith(element);
  });
  while (list.children.length > fresh.length) list.lastElementChild?.remove();
}
