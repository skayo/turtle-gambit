import assert from "node:assert/strict";
import { before, test } from "node:test";
import type { SendAnswer } from "./answer.ts";
import { PlannedList } from "./planned-list.ts";
import type { Preview } from "./work-left.ts";

const LINE = 24;
const ROW_HEIGHT = 3 * LINE;
const LETTER_WIDTH = 12;

/** As much of an element as the list needs. */
class FakeElement extends EventTarget {
  className = "";
  hidden = false;
  inert = false;
  value = "";
  style: Record<string, string> = {};
  dataset: Record<string, string> = {};
  parent: FakeElement | undefined;
  children: FakeElement[] = [];
  private text = "";

  get textContent(): string {
    return this.text + this.children.map((one) => one.textContent).join("");
  }
  set textContent(text: string) {
    this.text = text;
  }
  get isConnected(): boolean {
    return this instanceof FakeList || Boolean(this.parent?.isConnected);
  }
  append(...children: (FakeElement | string)[]): void {
    for (const child of children) {
      if (typeof child === "string") this.text += child;
      else this.insertBefore(child, null);
    }
  }
  insertBefore(child: FakeElement, next: FakeElement | null): void {
    child.remove();
    child.parent = this;
    const at = next ? this.children.indexOf(next) : this.children.length;
    this.children.splice(at, 0, child);
  }
  remove(): void {
    this.parent?.children.splice(this.parent.children.indexOf(this), 1);
    this.parent = undefined;
  }
  contains(): boolean {
    return false;
  }
  focus(): void {}
  /** As high as its lines, unless the list holds it at some height. */
  get height(): number {
    const lines = this.children.filter((one) => !one.hidden && !one.isEmpty);
    return Number.parseFloat(this.style.height ?? "") || lines.length * LINE;
  }
  private get isEmpty(): boolean {
    return ["said", "notes"].includes(this.className) && !this.textContent;
  }
  getBoundingClientRect(): Pick<DOMRect, "left" | "top" | "width" | "height"> {
    const list = this.parent;
    if (!(list instanceof FakeList)) {
      return { left: 0, top: 0, width: 0, height: 0 };
    }
    const above = list.children.slice(0, list.children.indexOf(this));
    const top = above.reduce((sum, { height }) => sum + height, 0);
    const { width, scrollTop } = list;
    return { left: 0, top: top - scrollTop, width, height: this.height };
  }
}

/** As wide as its longest name, and scrolled to its end if it's higher than what shows. */
class FakeList extends FakeElement {
  room = Number.POSITIVE_INFINITY;

  get scrollTop(): number {
    const all = this.children.reduce((sum, { height }) => sum + height, 0);
    return Math.max(0, all - this.room);
  }
  get width(): number {
    const held = Number.parseFloat(this.style.width ?? "");
    if (held) return held;
    const names = this.children.map(({ children: [leads] }) => leads);
    const lengths = names.map((name) => name?.textContent.length ?? 0);
    return LETTER_WIDTH * Math.max(0, ...lengths);
  }
  override getBoundingClientRect() {
    const { width, height } = this;
    return { left: 0, top: 0, width, height };
  }
}

before(() => {
  const createElement = () => new FakeElement();
  Object.assign(globalThis, { document: { createElement } });
});

test("a press right after the buttons moved sideways does nothing", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { show, press, sent } = listOf();

  show(work(7));
  mock.timers.tick(1000);
  show(work(7), work(12, "a_much_longer_name"));
  press(0, "Accept");
  assert.deepEqual(sent, []);
  mock.timers.tick(1000);
  press(0, "Accept");
  assert.deepEqual(sent, ["7 accept"]);
});

test("a press right after a list that scrolls moved does nothing", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { list, show, press, sent } = listOf();
  list.room = 2 * ROW_HEIGHT;

  show(work(5), work(7), work(8));
  mock.timers.tick(1000);
  show(work(5), work(7)); // which puts 7 where 8 was
  press(1, "Decline");
  assert.deepEqual(sent, []);
});

test("a press counts while nothing moves, whatever else changes", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { show, press, sent } = listOf();

  show(work(7));
  mock.timers.tick(1000);
  show(work(7), work(8));
  press(0, "Retry");
  assert.deepEqual(sent, ["7 retry"]);
});

test("no second click in the same place answers another plan", ({ mock }) => {
  mock.timers.enable({ apis: ["Date"] });
  const { list, show, click, sent } = listOf();
  show(work(6), work(7), work(8));
  mock.timers.tick(1000);

  list.dispatchEvent(new Event("mouseenter"));
  click(0, "Decline");
  show(work(7), work(8));
  mock.timers.tick(60_000);
  click(0, "Decline");
  assert.deepEqual(sent, ["6 decline"]);

  list.dispatchEvent(new Event("mouseleave"));
  mock.timers.tick(1000);
  click(0, "Decline");
  assert.deepEqual(sent, ["6 decline", "7 decline"]);
});

test("a plan that takes the place of another under the pointer has no buttons until it leaves", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { list, show, click, sent } = listOf();
  show(work(6), work(7));
  mock.timers.tick(1000);

  list.dispatchEvent(new Event("mouseenter"));
  show({ ...work(6), id: "not started, the second" }, work(7));
  mock.timers.tick(60_000);
  click(0, "Retry");
  assert.deepEqual(sent, []);
  assert.match(list.children[0]?.textContent ?? "", /New, in place of/);

  list.dispatchEvent(new Event("mouseleave"));
  mock.timers.tick(1000);
  click(0, "Retry");
  assert.deepEqual(sent, ["the second retry"]);
});

test("nothing in the list moves under the pointer", ({ mock }) => {
  mock.timers.enable({ apis: ["Date"] });
  const { list, planned, show, topOf } = listOf();
  const retry = {
    verdict: "retry",
    note: "a flat roof",
    heard: false,
  } as const;
  show(work(6), work(7));

  list.dispatchEvent(new Event("mouseenter"));
  const width = list.width;
  planned.hear([{ ...retry, preview: work(6).id }]);
  assert.equal(topOf(7), ROW_HEIGHT);
  show(work(8, "a_much_longer_name"), work(7));
  assert.deepEqual([topOf(6), topOf(7), topOf(8)], [0, 1, 2].map(rowsDown));
  assert.equal(list.width, width);

  list.dispatchEvent(new Event("mouseleave"));
  assert.deepEqual([topOf(8), topOf(7)], [0, 1].map(rowsDown));
  assert.ok(list.width > width);
});

test("a note that wasn't sent is back once its work is shown again", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { show, noteOf, problem } = listOf();

  show(work(7), work(8));
  noteOf(0).value = "with a flat roof";
  show();
  assert.match(problem.textContent, /^Turtle 7: it went off the map before/);
  problem.textContent = "";
  show();
  assert.equal(problem.textContent, "");

  show({ ...work(7), id: "after a restart" }, work(8));
  assert.equal(noteOf(0).value, "with a flat roof");
  assert.equal(noteOf(1).value, "");
});

function rowsDown(rows: number): number {
  return rows * ROW_HEIGHT;
}

function work(turtle: number, name = "dig"): Preview {
  const nothing = { areas: [], sites: [], digs: [], blocks: [] };
  const id = `not started ${turtle}`;
  return { id, turtle, name, arguments: {}, stage: "not started", ...nothing };
}

function listOf() {
  const list = new FakeList();
  const problem = new FakeElement();
  const sent: string[] = [];
  const send: SendAnswer = async ({ preview, verdict }) => {
    sent.push(`${preview.replace(/^not started,? /, "")} ${verdict}`);
    return undefined;
  };
  const planned = new PlannedList(
    list as unknown as HTMLElement,
    problem as unknown as HTMLElement,
    () => {},
    send,
  );
  const partsOf = (row: number) => list.children[row]?.children ?? [];
  const press = (row: number, says: string) =>
    partsOf(row)[2]
      ?.children.find(({ textContent }) => textContent === says)
      ?.dispatchEvent(new Event("click"));
  return {
    list,
    planned,
    problem,
    sent,
    show: (...previews: Preview[]) => planned.show(previews),
    noteOf: (row: number) => partsOf(row)[1]?.children[0] as FakeElement,
    press,
    /** Presses a button only if it's there for a pointer. */
    click: (row: number, says: string) => {
      const isThere = !list.children[row]?.inert && !partsOf(row)[2]?.hidden;
      if (isThere) press(row, says);
    },
    topOf: (turtle: number) =>
      list.children
        .find(({ textContent }) => textContent.startsWith(`Turtle ${turtle}`))
        ?.getBoundingClientRect().top,
  };
}
