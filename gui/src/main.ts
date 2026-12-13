import "./style.css";
import { Deeds } from "./deeds.ts";
import type { View } from "./map-view/block-cubes.ts";
import { MapView } from "./map-view/map-view.ts";
import { playStripMine } from "./sample/play.ts";
import { SeenWorld } from "./seen-world.ts";
import { Textures } from "./textures.ts";
import type { Turtle, Update } from "./turtle.ts";
import { TurtlePanel } from "./turtle-panel.ts";

const textures = await Textures.load();
const seen = new SeenWorld();
const deeds = new Deeds();
let turtle: Turtle | undefined;

const map = new MapView(
  document.getElementById("map") as HTMLElement,
  seen,
  textures,
  () => panel.toggle(),
);
const panel = new TurtlePanel(
  document.getElementById("panel") as HTMLElement,
  textures,
  (isOpen) => map.markSelected(isOpen),
);

for (const choice of document.querySelectorAll<HTMLInputElement>(
  "#views input",
)) {
  const show = () => map.show(choice.value as View);
  choice.addEventListener("change", show);
  if (choice.checked) show();
}

playStripMine(receive);

function receive(update: Update): void {
  switch (update.kind) {
    case "turtle":
      turtle = update.turtle;
      map.turtleChanged(turtle);
      break;
    case "block":
      if (seen.see(update.position, update.block)) {
        map.blockChanged(update.position);
      }
      break;
    case "command":
      deeds.add(update.command);
  }
  if (turtle) panel.show({ turtle, seen, deeds });
}
