import type { Control, Turtle, Update } from "../turtle.ts";
import { type Step, stripMine } from "./strip-mine.ts";

const TICK_MS = 50;
const WORKED_ALREADY_MS = 220_000;

/**
 * Plays the made up mine as fast as a real turtle works, from part way in.
 * Returns what stops its turtle and lets it go on.
 */
export function playStripMine(
  receive: (update: Update) => void,
): (control: Control) => Promise<void> {
  const hasScanner = new URLSearchParams(location.search).has("scanner");
  let now = Date.now() - WORKED_ALREADY_MS;
  let turtle: Turtle;
  let next: number;
  const steps = stripMine(hasScanner, () => new Date(now));

  const take = (): Step | undefined => {
    const step: Step | undefined = steps.next().value;
    for (const update of step?.updates ?? []) {
      if (update.kind === "turtle") turtle = update.turtle;
      receive(update);
    }
    now += (step?.ticks ?? 0) * TICK_MS;
    return step;
  };
  const keepTaking = () => {
    const step = take();
    if (step) next = window.setTimeout(keepTaking, step.ticks * TICK_MS);
  };
  while (now < Date.now()) take();
  keepTaking();
  addLinks();
  return async (control) => {
    clearTimeout(next);
    if (control === "resume") keepTaking();
    else receive({ kind: "turtle", turtle: { ...turtle, stopped: true } });
  };
}

function addLinks(): void {
  const links = document.createElement("nav");
  links.id = "sample";
  links.append("Made up mine:");
  const mines = {
    "turtle alone": "/?sample",
    "with a Geo Scanner": "/?sample&scanner",
  };
  for (const [name, address] of Object.entries(mines)) {
    const link = document.createElement("a");
    link.href = address;
    link.textContent = name;
    if (link.href === location.href) link.ariaCurrent = "page";
    links.append(link);
  }
  document.querySelector("main")?.append(links);
}
