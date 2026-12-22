import { arrange, make } from "./elements.ts";
import type { Request } from "./request.ts";
import { NOT_SEEN, readOf } from "./words.ts";
import type { Position } from "./world.ts";

type Row = { element: HTMLElement; status: HTMLElement };

/** What people asked for, and whether an agent has read it. */
export class RequestList {
  private readonly list: HTMLElement;
  private readonly nameOf: (block: string) => string;
  private readonly onPick: (position: Position) => void;
  private readonly rows = new Map<number, Row>();

  constructor(
    list: HTMLElement,
    nameOf: (block: string) => string,
    onPick: (position: Position) => void,
  ) {
    this.list = list;
    this.nameOf = nameOf;
    this.onPick = onPick;
  }

  show(requests: readonly Request[]): void {
    const rows = requests.map((request) => {
      const row = this.rows.get(request.id) ?? this.add(request);
      row.status.textContent = readOf(request.heard);
      return row.element;
    });
    const isNew = rows.some((row) => !row.isConnected);
    arrange(this.list, rows);
    // The newest from its first line, also where the list is lower than that.
    const newest = rows.at(-1);
    if (isNew && newest) {
      this.list.scrollTop = newest.offsetTop - this.list.offsetTop;
    }
    const shown = new Set(requests.map(({ id }) => id));
    for (const id of this.rows.keys()) {
      if (!shown.has(id)) this.rows.delete(id);
    }
  }

  private add({ id, position, block, text }: Request): Row {
    const status = make("span", "status");
    status.role = "status";
    const name = block === null ? NOT_SEEN : this.nameOf(block);
    const leads = make("button", "planned-row", make("span", "", name), status);
    leads.dataset.tooltip = "Click to go there";
    leads.dataset.tooltipSide = "beside";
    leads.addEventListener("click", () => this.onPick(position));
    const words = make("p", "notes", text);
    const row = { element: make("li", "", leads, words), status };
    this.rows.set(id, row);
    return row;
  }
}
