import "./style.css";
import { Absence } from "./absence.ts";
import { Chat } from "./chat.ts";
import { make, refresh } from "./elements.ts";
import { Fleet } from "./fleet.ts";
import { loadFonts } from "./fonts.ts";
import { keyList } from "./key-list.ts";
import {
  askBase,
  askStorage,
  follow,
  send,
  sendAnswer,
  sendRequest,
} from "./live.ts";
import { MapView } from "./map-view/map-view.ts";
import { PlannedList } from "./planned-list.ts";
import { RequestForm } from "./request-form.ts";
import { RequestList } from "./request-list.ts";
import { SeenWorld } from "./seen-world.ts";
import { isPlainPress } from "./shortcuts.ts";
import { StorageWindow } from "./storage-window.ts";
import { Textures } from "./textures.ts";
import { Tooltip } from "./tooltip.ts";
import type { Update } from "./turtle.ts";
import { TurtleList } from "./turtle-list.ts";
import { TurtlePanel } from "./turtle-panel.ts";
import { WindowKeys } from "./window-keys.ts";
import { type Notice, noticesOf, titleOf, troublesOf } from "./words.ts";
import { WorkAhead } from "./work-ahead.ts";

const notices = document.getElementById("notices") as HTMLElement;
const troubles = document.getElementById("troubles") as HTMLElement;
const isSample =
  import.meta.env.DEV && new URLSearchParams(location.search).has("sample");
const receiver = Promise.withResolvers<typeof receive>();
// Before the rest is there, since the map takes the control server a while.
if (!isSample) follow(receiver.promise);
const [textures] = await Promise.all([Textures.load(), loadFonts()]);
const seen = new SeenWorld();
const fleet = new Fleet();
const work = new WorkAhead(seen);
const tooltip = new Tooltip(document.getElementById("tooltip") as HTMLElement);
let sendControl = send;

// Before the rest, so that Escape closes what is on top.
const keys = document.getElementById("keys") as HTMLElement;
keys.querySelector(".content")?.append(...keyList());
const chatElement = document.getElementById("chat") as HTMLElement;
const chat = new Chat(chatElement, textures, goTo, () =>
  troublesOf(fleet, new Date()),
);
const storageElement = document.getElementById("storage") as HTMLElement;
const storage = new StorageWindow(
  storageElement,
  textures,
  tooltip,
  askStorage,
);
new Absence(document, localStorage, (since) => {
  chat.sumUp(since);
  storage.since = since;
});
const windows = new WindowKeys(document, [
  { code: "KeyH", element: keys, onOpen: () => {} },
  { code: "KeyT", element: chatElement, onOpen: () => chat.scrollDown() },
  { code: "KeyE", element: storageElement, onOpen: () => storage.open() },
]);
for (const button of document.querySelectorAll<HTMLElement>(
  "#windows button[data-code]",
)) {
  windows.connect(button.dataset.code ?? "", button);
}

const mapElement = document.getElementById("map") as HTMLElement;
const corner = document.getElementById("corner") as HTMLElement;
const chunks = document.getElementById("chunks") as HTMLElement;
const edge = document.getElementById("edge") as HTMLElement;
const map = new MapView(
  mapElement,
  corner,
  seen,
  textures,
  toggleScreen,
  (selected) => form.show(selected),
  goTo,
  (areShown) => {
    chunks.ariaPressed = `${areShown}`;
  },
  ({ isKnown, isShown }) => {
    edge.hidden = !isKnown;
    edge.ariaPressed = `${isShown}`;
  },
);
chunks.addEventListener("click", () => map.toggleBorders());
edge.addEventListener("click", () => map.toggleEdge());
const form = new RequestForm(
  document.getElementById("request") as HTMLElement,
  sendRequest,
  () => map.deselect(),
  () => map.say("The request is sent"),
);
document.addEventListener("keydown", (event) => {
  if (event.key.toLowerCase() !== "r" || !isPlainPress(event)) return;
  if (!map.selectSomething()) return;
  event.preventDefault(); // the letter doesn't belong in the field
  form.focus();
});
const list = new TurtleList(
  document.getElementById("turtles") as HTMLElement,
  textures,
  pick,
);
const planned = new PlannedList(
  document.getElementById("planned") as HTMLElement,
  document.getElementById("lost-answer") as HTMLElement,
  (preview) => map.goToWork(preview),
  sendAnswer,
);
const requests = new RequestList(
  document.getElementById("requests") as HTMLElement,
  (block) => textures.nameOf(block),
  (position) => map.goToPlace(position),
);
const panel = new TurtlePanel(
  document.getElementById("panel") as HTMLElement,
  tooltip,
  textures,
  (control, id) => sendControl(control, id),
  (isOpen) => {
    map.markOpen(isOpen);
    makeRoom();
    if (!isOpen) takeFocusBack();
  },
);
// After the map's own, so that the turtle's place is known in the new window.
new ResizeObserver(() => makeRoom()).observe(mapElement);

if (isSample) {
  const { playStripMine } = await import("./sample/play.ts");
  sendControl = playStripMine(receive);
} else {
  receiver.resolve(receive);
}

/** Puts the open screen beside its turtle, and has what else is over the map keep off it. */
function makeRoom(turtle = map.followedInWindow): void {
  const list = corner.getBoundingClientRect();
  panel.makeWay({ window: map.window, list, turtle });
  map.keepClear(panel.cover);
  form.placeIn(map.window, panel.cover, map.clear);
}

/** Opens a turtle's screen, or closes it if it's the one that's open. */
function toggleScreen(id: number): void {
  const isShown = panel.isOpen && id === map.followedId;
  if (!isShown) map.follow(id);
  if (isShown || !panel.isOpen) panel.toggle();
  else makeRoom();
  if (panel.isOpen && map.isOnItsWay) goTo(id);
  showFollowed();
}

/** Goes to a turtle, or opens its screen if the map is there already. */
function pick(id: number): void {
  if (map.isAt(id)) toggleScreen(id);
  else goTo(id);
}

/** Brings a turtle to the middle of what its screen leaves of the map. */
function goTo(id: number): void {
  makeRoom([]); // so the screen can be anywhere
  map.goTo(id);
  showFollowed();
}

/**
 * Only if something had it. After a click nothing does, and then flying up with
 * Space would open the screen again.
 */
function takeFocusBack(): void {
  const { followedId: id } = map;
  const hadFocus = document.activeElement !== document.body;
  if (hadFocus && id !== undefined) list.focusOn(id);
}

function receive(update: Update): void {
  fleet.hear(update);
  switch (update.kind) {
    case "block":
      if (seen.see(update.position, update.block)) {
        work.blockChanged(update.position);
        map.blockChanged(update.position);
      }
      break;
    case "previews":
      work.hear(update.previews);
      map.showWork(work.all);
      planned.show(work.notStarted);
      tooltip.refresh(); // the pointer can be on one that's gone
      showList();
      break;
    case "answers":
      planned.hear(update.answers);
      tooltip.refresh();
      break;
    case "requests":
      requests.show(update.requests);
      break;
    case "turtle":
      map.turtleChanged(update.turtle);
      showList();
      tell();
      break;
    case "news":
      chat.hear(update.news, update.areNew);
      break;
    case "start":
      work.forget();
      chat.startAnew();
      showBase();
      tell();
      break;
    case "loading":
    case "lost":
    case "unplaced":
      tell();
  }
  showScreen();
}

async function showBase(): Promise<void> {
  try {
    map.showBase(await askBase());
  } catch (problem) {
    console.warn("Where the base ends isn't known:", problem);
  }
}

function showFollowed(): void {
  showList();
  showScreen();
}

function showList(): void {
  list.show(fleet.turtles, map.followedId, work);
}

function showScreen(): void {
  const { followedId: id } = map;
  const turtle = id !== undefined && fleet.turtle(id);
  if (!turtle) return;
  const shareDone = work.shareDoneBy(id);
  panel.show({ turtle, seen, deeds: fleet.deedsOf(id), shareDone });
}

function tell(): void {
  const now = new Date();
  refresh(notices, noticesOf(fleet).map(lineFor));
  document.title = titleOf(fleet, now);
  const news = troublesOf(fleet, now);
  // The same words again would be read out again.
  if (news !== troubles.textContent) troubles.textContent = news;
}

function lineFor({ words, isTrouble }: Notice): HTMLElement {
  return make("p", isTrouble ? "notice trouble" : "notice", words);
}
