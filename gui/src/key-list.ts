import { make } from "./elements.ts";

type Row = readonly [keys: readonly string[], does: string];

const KEYS: Record<string, readonly Row[]> = {
  "Fly the view": [
    [["W", "A", "S", "D"], "Ahead, left, back, and right"],
    [["Space", "Shift"], "Up and down"],
    [["Arrows"], "Look around"],
    [["+", "-"], "Closer and farther, as the wheel does"],
    [["Drag"], "Turn, or move with the right button"],
    [["Double click"], "Go to a block"],
  ],
  "Ask an agent for something": [
    [["Click"], "Select the block that it's about"],
    [["R"], "Write about that one, or the one you point at"],
  ],
  Turtles: [
    [["1", "to", "9"], "Go to a turtle, and again opens its screen"],
    [["F"], "Go back to the turtle"],
    [["Esc"], "Close a screen"],
  ],
  "The map": [
    [["E"], "Open the storage"],
    [["T"], "Show the news of the last day"],
    [["C"], "Copy the coordinates of the block you point at"],
    [["G"], "Show chunk borders"],
    [["B"], "Show where the base ends"],
    [["H"], "Show this list"],
  ],
};

/** Every key that does something on the page, in the order it's learned. */
export function keyList(): HTMLElement[] {
  return Object.entries(KEYS).flatMap(([title, rows]) => [
    make("h3", "", title),
    make("dl", "", ...rows.map(rowFor)),
  ]);
}

function rowFor([keys, does]: Row): HTMLElement {
  const names = keys.map((key) =>
    key === "to" ? make("span", "", key) : make("kbd", "key", key),
  );
  return make("div", "", make("dt", "", ...names), make("dd", "", does));
}
