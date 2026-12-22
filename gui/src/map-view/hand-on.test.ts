import assert from "node:assert/strict";
import { test } from "node:test";
import { handOn } from "./hand-on.ts";

class Press extends Event {
  readonly clientX: number;

  constructor(type: string, init: EventInit & { clientX?: number }) {
    super(type, init);
    this.clientX = init.clientX ?? 0;
  }
}

test("the map gets what happens on a name, as if it happened there", () => {
  const [names, map] = [new EventTarget(), new EventTarget()];
  handOn(["wheel"], names, map);
  const got: Event[] = [];
  map.addEventListener("wheel", (event) => got.push(event));
  map.addEventListener("pointerdown", (event) => got.push(event));

  names.dispatchEvent(new Press("wheel", { clientX: 300 }));
  names.dispatchEvent(new Press("pointerdown", { clientX: 300 }));

  assert.equal(got.length, 1);
  assert.ok(got[0] instanceof Press);
  assert.equal(got[0].clientX, 300);
});

test("the page doesn't scroll or open a menu where the map keeps it from that", () => {
  const [names, map] = [new EventTarget(), new EventTarget()];
  handOn(["wheel", "contextmenu"], names, map);
  map.addEventListener("wheel", (event) => event.preventDefault());

  const [wheel, menu] = ["wheel", "contextmenu"].map(
    (type) => new Press(type, { cancelable: true }),
  ) as [Press, Press];
  names.dispatchEvent(wheel);
  names.dispatchEvent(menu);

  assert.equal(wheel.defaultPrevented, true);
  assert.equal(menu.defaultPrevented, false);
});
