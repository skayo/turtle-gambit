import assert from "node:assert/strict";
import { test } from "node:test";
import { Tooltip } from "./tooltip.ts";

test("the tip goes once what it's about is gone, though the pointer is still", () => {
  const page = new EventTarget();
  const named = { dataset: { tooltip: "Stop Turtle 8" } };
  const button = { closest: () => named };
  const map = { closest: () => null };
  let under: unknown = button;
  Object.assign(globalThis, {
    document: { documentElement: page, elementFromPoint: () => under },
    window: { innerWidth: 1728, innerHeight: 1000 },
  });
  const tip = { hidden: true, textContent: "", style: {} };
  new Tooltip(tip as unknown as HTMLElement);
  const tell = (kind: string) =>
    page.dispatchEvent(
      Object.assign(new Event(kind), { clientX: 900, clientY: 300 }),
    );

  tell("pointermove");
  assert.deepEqual([tip.hidden, tip.textContent], [false, "Stop Turtle 8"]);
  under = map;
  tell("pointerover"); // as a browser says once something else is there
  assert.equal(tip.hidden, true);
});
