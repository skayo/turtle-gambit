import { colorOf } from "./colors.ts";
import type { Deeds, Round } from "./deeds.ts";
import type { SeenWorld } from "./seen-world.ts";
import type { Stack, Turtle } from "./turtle.ts";
import { nameOf, statusOf } from "./words.ts";
import { AHEAD, DOWN, plus, turnedRight, UP } from "./world.ts";

const ROUNDS_SHOWN = 8;

type Known = { turtle: Turtle; seen: SeenWorld; deeds: Deeds };

/** Everything known about one turtle, in words. It draws only while open. */
export class TurtlePanel {
  private readonly panel: HTMLElement;
  private readonly onToggle: (isOpen: boolean) => void;
  private known: Known | undefined;
  private frameRequested = false;

  constructor(panel: HTMLElement, onToggle: (isOpen: boolean) => void) {
    this.panel = panel;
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
    const { id, position, facing, fuel, slots, selectedSlot } = turtle;
    const { x, y, z } = position;
    this.part("h2").textContent = `Turtle ${id}`;
    this.part(".status").textContent = statusOf(turtle, new Date());

    refresh(this.part(".facts"), [
      row("At", make("dd", "", `${x} ${y} ${z}`)),
      row("Facing", make("dd", "", facing)),
      row("Fuel", make("dd", "", fuel.toLocaleString())),
    ]);

    const around = {
      Ahead: AHEAD[facing],
      Above: UP,
      Below: DOWN,
      Left: AHEAD[turnedRight(facing, 3)],
      Right: AHEAD[turnedRight(facing, 1)],
      Behind: AHEAD[turnedRight(facing, 2)],
    };
    refresh(
      this.part(".sees"),
      Object.entries(around).map(([direction, toward]) =>
        row(direction, sight(seen.blockAt(plus(position, toward)))),
      ),
    );

    refresh(
      this.part(".holds"),
      slots.map((stack, i) => slot(stack, i + 1 === selectedSlot)),
    );

    const lines = deeds
      .newestFirst(ROUNDS_SHOWN)
      .map((round, i) => line(round, i === 0 ? deeds.latest : undefined));
    refresh(
      this.part(".did"),
      lines.length > 0 ? lines : [make("li", "", "nothing yet")],
    );
  }

  private part(selector: string): HTMLElement {
    return this.panel.querySelector(selector) as HTMLElement;
  }
}

function row(label: string, value: HTMLElement): HTMLElement {
  return make("div", "", make("dt", "", label), value);
}

function sight(block: string | null | undefined): HTMLElement {
  if (block === undefined) return make("dd", "empty", "not seen");
  if (block === null) return make("dd", "empty", "nothing");
  return colored(make("dd", "", nameOf(block)), block);
}

function slot(stack: Stack | null, isSelected: boolean): HTMLElement {
  const selected = isSelected ? "selected" : "";
  if (!stack) return make("li", selected);
  return colored(
    make(
      "li",
      selected,
      make("span", "count", String(stack.count)),
      make("span", "name", nameOf(stack.name)),
    ),
    stack.name,
  );
}

function line({ deeds, times }: Round, latest?: number): HTMLElement {
  const item = make("li", "");
  deeds.forEach(({ text, failed }, i) => {
    const when = i === latest ? "latest" : "";
    if (i > 0) item.append(", ");
    item.append(make("span", failed ? `${when} failed` : when, text));
  });
  if (times > 1) item.append(` ×${times}`);
  return item;
}

function colored(element: HTMLElement, id: string): HTMLElement {
  element.classList.add("colored");
  element.style.setProperty("--color", colorOf(id));
  element.title = id;
  return element;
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
