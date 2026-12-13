import { arrange, make, refresh } from "./elements.ts";
import type { Textures } from "./textures.ts";
import type { Turtle } from "./turtle.ts";
import { nameOf, type Status, statusOf } from "./words.ts";
import type { WorkAhead } from "./work-ahead.ts";

type Row = {
  element: HTMLElement;
  button: HTMLElement;
  key: HTMLElement;
  tools: HTMLElement;
  status: HTMLElement;
};

/** Every turtle and what it's doing, with a number key that leads to it. */
export class TurtleList {
  private readonly list: HTMLElement;
  private readonly textures: Textures;
  private readonly onPick: (id: number) => void;
  private readonly rows = new Map<number, Row>();
  private turtles: readonly Turtle[] = [];

  constructor(
    list: HTMLElement,
    textures: Textures,
    onPick: (id: number) => void,
  ) {
    this.list = list;
    this.textures = textures;
    this.onPick = onPick;
    document.addEventListener("keydown", (event) => {
      const isShortcut = event.metaKey || event.ctrlKey || event.altKey;
      if (isShortcut || event.repeat) return;
      const turtle = this.turtles[numberOn(event.code) - 1];
      if (turtle) onPick(turtle.id);
    });
  }

  show(
    turtles: readonly Turtle[],
    followed: number | undefined,
    work: Pick<WorkAhead, "shareDoneBy">,
  ): void {
    this.turtles = turtles;
    const rows = turtles.map((turtle, i) => {
      const row = this.rows.get(turtle.id) ?? this.add(turtle);
      const shareDone = work.shareDoneBy(turtle.id);
      this.fill(row, turtle, i + 1, statusOf(turtle, new Date(), shareDone));
      row.button.ariaCurrent = turtle.id === followed ? "true" : null;
      return row.element;
    });
    arrange(this.list, rows);
  }

  focusOn(id: number): void {
    this.rows.get(id)?.button.focus();
  }

  private fill(
    row: Row,
    turtle: Turtle,
    number: number,
    { full, isTrouble }: Status,
  ): void {
    const hasKey = number <= 9;
    const press = hasKey ? `Press ${number}` : "Click";
    row.key.textContent = hasKey ? `${number}` : "";
    row.status.textContent = full;
    row.status.className = isTrouble ? "status trouble" : "status";
    row.button.dataset.tooltip = `${press} to go there\n${press} again to open its screen`;
    refresh(row.tools, this.toolsOf(turtle));
  }

  private toolsOf({ upgrades }: Turtle): HTMLElement[] {
    const carried = [upgrades.left, upgrades.right].filter((id) => id !== null);
    return carried.map((id) => {
      const tool = make("span", "tool");
      tool.style.setProperty("--icon", this.textures.iconOf(id));
      return tool;
    });
  }

  private add(turtle: Turtle): Row {
    const key = make("kbd", "key");
    const tools = make("span", "carried");
    const name = make("span", "", nameOf(turtle));
    const status = make("span", "status");
    const button = make("button", "turtle-row", key, tools, name, status);
    button.dataset.tooltipSide = "beside";
    button.addEventListener("click", () => this.onPick(turtle.id));
    const row = { element: make("li", "", button), button, key, tools, status };
    this.rows.set(turtle.id, row);
    return row;
  }
}

/** The number on a key, also in the number pad, or 0 if it has none. */
export function numberOn(code: string): number {
  return Number(/^(?:Digit|Numpad)([1-9])$/.exec(code)?.[1] ?? 0);
}
