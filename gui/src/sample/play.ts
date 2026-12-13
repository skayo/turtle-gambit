import type { Update } from "../turtle.ts";
import { type Step, stripMine } from "./strip-mine.ts";

const TICK_MS = 50;
const STEPS_ALREADY_TAKEN = 490;

/** Plays the made up mine as fast as a real turtle works, from part way in. */
export function playStripMine(receive: (update: Update) => void): void {
  const hasScanner = new URLSearchParams(location.search).has("scanner");
  const steps = stripMine(hasScanner);

  const take = (): Step | undefined => {
    const step: Step | undefined = steps.next().value;
    step?.updates.forEach(receive);
    return step;
  };
  const keepTaking = () => {
    const step = take();
    if (step) setTimeout(keepTaking, step.ticks * TICK_MS);
  };
  for (let i = 0; i < STEPS_ALREADY_TAKEN; i++) take();
  keepTaking();
  markCurrentLink();
}

function markCurrentLink(): void {
  const links = document.querySelectorAll<HTMLAnchorElement>("#sample a");
  for (const link of links) {
    if (link.href === location.href) link.ariaCurrent = "page";
  }
}
