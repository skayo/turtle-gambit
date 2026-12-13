import "./style.css";
import type { View } from "./map-view/block-cubes.ts";
import { MapView } from "./map-view/map-view.ts";
import { type Step, stripMine } from "./sample/strip-mine.ts";

const TICK_MS = 50;
const STEPS_ALREADY_TAKEN = 640;

const map = new MapView(document.getElementById("map") as HTMLElement);

for (const choice of document.querySelectorAll<HTMLInputElement>(
  "#views input",
)) {
  const show = () => map.show(choice.value as View);
  choice.addEventListener("change", show);
  if (choice.checked) show();
}

const hasScanner = new URLSearchParams(location.search).has("scanner");
const steps = stripMine(hasScanner);
for (let i = 0; i < STEPS_ALREADY_TAKEN; i++) show(steps.next().value);
playNextStep();

for (const link of document.querySelectorAll<HTMLAnchorElement>("#sample a")) {
  if (link.href === location.href) link.ariaCurrent = "page";
}

function playNextStep(): void {
  const step: Step | undefined = steps.next().value;
  if (!step) return;
  show(step);
  setTimeout(playNextStep, step.ticks * TICK_MS);
}

function show(step: Step | undefined): void {
  for (const update of step?.updates ?? []) map.apply(update);
}
