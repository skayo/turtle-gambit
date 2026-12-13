import "./style.css";
import { Deeds } from "./deeds.ts";
import { loadFonts } from "./fonts.ts";
import { follow, send } from "./live.ts";
import { MapView } from "./map-view/map-view.ts";
import { SeenWorld } from "./seen-world.ts";
import { Textures } from "./textures.ts";
import type { Turtle, Update } from "./turtle.ts";
import { TurtlePanel } from "./turtle-panel.ts";
import { noticeOf } from "./words.ts";

const notice = document.getElementById("notice") as HTMLElement;
const [textures] = await Promise.all([Textures.load(), loadFonts()]);
const seen = new SeenWorld();
let deeds = new Deeds();
let turtle: Turtle | undefined;
let sendControl = send;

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
  (control, id) => sendControl(control, id),
  (isOpen) => {
    map.markSelected(isOpen);
    makeRoom();
  },
);
window.addEventListener("resize", makeRoom);

const wantsSample = new URLSearchParams(location.search).has("sample");
if (import.meta.env.DEV && wantsSample) {
  const { playStripMine } = await import("./sample/play.ts");
  sendControl = playStripMine(receive);
} else {
  follow(receive);
}

function makeRoom(): void {
  map.keepClear(panel.cover);
}

function receive(update: Update): void {
  switch (update.kind) {
    case "start":
      deeds = new Deeds();
      break;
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
  tell(update);
  if (turtle) panel.show({ turtle, seen, deeds });
}

function tell(update: Update): void {
  const news = noticeOf(update, new Date());
  if (!news || news.words === notice.textContent) return;
  notice.textContent = news.words;
  notice.classList.toggle("trouble", news.isTrouble);
  document.title = news.isTrouble ? news.words : "Turtle Gambit";
}
