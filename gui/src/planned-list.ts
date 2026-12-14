import { make, refresh } from "./elements.ts";
import { calledBy, plannedName } from "./words.ts";
import type { Preview } from "./work-left.ts";

/** The jobs and goals that somebody only asked to see. A click leads to one. */
export class PlannedList {
  private readonly list: HTMLElement;
  private previews: readonly Preview[] = [];

  constructor(list: HTMLElement, onPick: (preview: Preview) => void) {
    this.list = list;
    // Not on each button, since `refresh` swaps those.
    list.addEventListener("click", ({ target }) => {
      const row = (target as Element).closest("li");
      const preview = row && this.previews[[...list.children].indexOf(row)];
      if (preview) onPick(preview);
    });
  }

  show(previews: readonly Preview[]): void {
    this.previews = previews;
    refresh(this.list, previews.map(rowFor));
  }
}

function rowFor(preview: Preview): HTMLElement {
  const name = make("span", "", plannedName(preview));
  const work = calledBy({ ...preview, script: preview.name });
  const status = make("span", "status", `${work}, not started`);
  const button = make("button", "planned-row", name, status);
  button.dataset.tooltip = "Click to see all of it";
  button.dataset.tooltipSide = "beside";
  return make("li", "", button);
}
