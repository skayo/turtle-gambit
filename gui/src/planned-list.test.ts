import assert from "node:assert/strict";
import { before, test } from "node:test";
import type { SendAnswer } from "./answer.ts";
import { PlannedList } from "./planned-list.ts";
import type { Preview } from "./work-left.ts";

const ROW_HEIGHT = 76;
const LETTER_WIDTH = 12;

/** As much of an element as the list needs. */
class FakeElement extends EventTarget {
  className = "";
  hidden = false;
  value = "";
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
  get offsetTop(): number {
    return (this.parent?.children.indexOf(this) ?? 0) * ROW_HEIGHT;
  }
  getBoundingClientRect(): { left: number; top: number; width: number } {
    const list = this.parent;
    if (!(list instanceof FakeList)) return { left: 0, top: 0, width: 0 };
    return {
      left: 0,
      top: this.offsetTop - list.scrollTop,
      width: list.width,
    };
  }
}

/** As wide as its longest name, and scrolled to its end if it's higher than what shows. */
class FakeList extends FakeElement {
  height = Number.POSITIVE_INFINITY;

  get scrollTop(): number {
    return Math.max(0, this.children.length * ROW_HEIGHT - this.height);
  }
  get width(): number {
    const names = this.children.map(({ children: [leads] }) => leads);
    const lengths = names.map((name) => name?.textContent.length ?? 0);
    return LETTER_WIDTH * Math.max(0, ...lengths);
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
  list.height = 2 * ROW_HEIGHT;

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
    sent.push(`${preview.replace("not started ", "")} ${verdict}`);
    return undefined;
  };
  const planned = new PlannedList(
    list as unknown as HTMLElement,
    problem as unknown as HTMLElement,
    () => {},
    send,
  );
  const partsOf = (row: number) => list.children[row]?.children ?? [];
  return {
    list,
    problem,
    sent,
    show: (...previews: Preview[]) => planned.show(previews),
    noteOf: (row: number) => partsOf(row)[1]?.children[0] as FakeElement,
    press: (row: number, says: string) =>
      partsOf(row)[2]
        ?.children.find(({ textContent }) => textContent === says)
        ?.dispatchEvent(new Event("click")),
  };
}
