import type { Control, Job, Turtle, Update } from "../turtle.ts";
import type { Preview } from "../work-left.ts";
import type { Position } from "../world.ts";
import { JOB, type Step, stripMine, workOf } from "./strip-mine.ts";

const TICK_MS = 50;
const WORKED_ALREADY_MS = 220_000;

const HOMES: readonly Position[] = [
  { x: 1200, y: -53, z: -870 },
  { x: 1252, y: -53, z: -870 },
  { x: 1200, y: -47, z: -900 },
];
const FAILED: Job = { ...JOB, state: "failed", problem: "lava is in the way" };

/**
 * Plays the made up mine as fast as real turtles work, from part way in. With
 * three turtles, the last one needs help. Returns what stops and resumes them.
 */
export function playStripMine(
  receive: (update: Update) => void,
): (control: Control, id: number) => Promise<void> {
  const hasThree = new URLSearchParams(location.search).has("three");
  const mines = hasThree
    ? HOMES.map((home, i) => new Mine(i + 1, home, receive))
    : HOMES.slice(0, 1).map((home) => new Mine(1, home, receive));
  receive({ kind: "previews", previews: mines.map(({ work }) => work) });
  if (hasThree) mines.at(-1)?.wait({ parked: true, job: FAILED });
  addLinks();
  return async (control, id) => {
    const mine = mines[id - 1];
    if (control === "resume") mine?.goOn();
    else mine?.wait({ stopped: true });
  };
}

class Mine {
  readonly work: Preview;
  private readonly receive: (update: Update) => void;
  private readonly steps: Generator<Step>;
  private now = Date.now() - WORKED_ALREADY_MS;
  private turtle: Turtle | undefined;
  private next: number | undefined;

  constructor(id: number, home: Position, receive: (update: Update) => void) {
    const hasScanner = new URLSearchParams(location.search).has("scanner");
    const miner = { id, home, clock: () => new Date(this.now) };
    this.receive = receive;
    this.work = workOf(miner);
    this.steps = stripMine(miner, hasScanner);
    while (this.now < Date.now()) this.take();
    this.goOn();
  }

  goOn(): void {
    const step = this.take();
    if (!step) return;
    this.next = window.setTimeout(() => this.goOn(), step.ticks * TICK_MS);
  }

  wait(state: Partial<Turtle>): void {
    clearTimeout(this.next);
    if (!this.turtle) return;
    this.receive({ kind: "turtle", turtle: { ...this.turtle, ...state } });
  }

  private take(): Step | undefined {
    const step: Step | undefined = this.steps.next().value;
    for (const update of step?.updates ?? []) {
      if (update.kind === "turtle") this.turtle = update.turtle;
      this.receive(update);
    }
    this.now += (step?.ticks ?? 0) * TICK_MS;
    return step;
  }
}

function addLinks(): void {
  const links = document.createElement("nav");
  links.id = "sample";
  links.append("Made up mine:");
  const mines = {
    "turtle alone": "/?sample",
    "with a Geo Scanner": "/?sample&scanner",
    "three turtles": "/?sample&three",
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
