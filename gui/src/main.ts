import "./style.css";
import { Deeds } from "./deeds.ts";
import { loadFonts } from "./fonts.ts";
import { MapView } from "./map-view/map-view.ts";
import { playStripMine } from "./sample/play.ts";
import { SeenWorld } from "./seen-world.ts";
import { Textures } from "./textures.ts";
import type { Turtle, Update } from "./turtle.ts";
import { TurtlePanel } from "./turtle-panel.ts";

const [textures] = await Promise.all([Textures.load(), loadFonts()]);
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
  document.getElementById("tooltip") as HTMLElement,
  textures,
  (isOpen) => {
    map.markSelected(isOpen);
    makeRoom();
  },
);
window.addEventListener("resize", makeRoom);

playStripMine(receive);

function makeRoom(): void {
  map.keepClear(panel.width);
}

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
