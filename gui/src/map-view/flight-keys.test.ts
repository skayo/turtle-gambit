import assert from "node:assert/strict";
import { test } from "node:test";
import { FlightKeys } from "./flight-keys.ts";

const focusable = (tag: string) => ({
  matches: (selector: string) => selector.split(", ").includes(tag),
  blur() {},
});
const BUTTON = focusable("button");
const LIST = focusable("ol");
const FIELD = focusable("input");

/** A page whose keys and clicks come at given times, in milliseconds. */
function pageWithKeys() {
  const window = new EventTarget();
  const body = {};
  const page = Object.assign(new EventTarget(), {
    body,
    defaultView: window,
    activeElement: body as object,
  });
  const keys = new FlightKeys(page as unknown as Document, () => {});
  const send = (type: string, at: number, about = {}, to: EventTarget = page) =>
    to.dispatchEvent(
      Object.defineProperties(
        Object.assign(new Event(type, { cancelable: true }), about),
        { timeStamp: { value: at } },
      ),
    );
  return {
    page,
    keys,
    down: (code: string, at: number, about = {}) =>
      send("keydown", at, { code, ...about }),
    up: (code: string, at: number) => send("keyup", at, { code }),
    press: (at: number) => send("pointerdown", at),
    click: (at: number, type = "click") => send(type, at, { detail: 1 }),
    leave: (at: number) => send("blur", at, {}, window),
  };
}

test("a key flies for as long as it's held, however often that's asked", () => {
  const { keys, down, up } = pageWithKeys();

  down("KeyW", 1000);
  assert.equal(keys.areHeld, true);
  assert.equal(keys.take(1250).ahead, 0.25);
  assert.equal(keys.take(1500).ahead, 0.25);
  up("KeyW", 1625);

  assert.equal(keys.areHeld, false);
  assert.equal(keys.take(2000).ahead, 0.125);
  assert.equal(keys.take(3000).ahead, 0);
});

test("a tap between two looks still counts", () => {
  const { keys, down, up } = pageWithKeys();

  down("Space", 1000);
  up("Space", 1125);

  assert.equal(keys.take(2000).up, 0.125);
});

test("each key has its way, and the one across from it goes back", () => {
  const { keys, down } = pageWithKeys();
  const ways = {
    KeyW: "ahead",
    KeyD: "right",
    Space: "up",
    ArrowRight: "lookRight",
    ArrowUp: "lookUp",
    Equal: "closer",
  } as const;
  const across = {
    KeyW: "KeyS",
    KeyD: "KeyA",
    Space: "ShiftLeft",
    ArrowRight: "ArrowLeft",
    ArrowUp: "ArrowDown",
    Equal: "Minus",
  } as const;

  for (const code of Object.keys(ways)) down(code, 0);
  const flown = keys.take(1000);
  for (const way of Object.values(ways)) assert.equal(flown[way], 1, way);

  for (const code of Object.values(across)) down(code, 1000);
  const still = keys.take(2000);
  for (const way of Object.values(ways)) assert.equal(still[way], 0, way);
});

test("a key with Command isn't for the map, and ends what's held", () => {
  const { keys, down } = pageWithKeys();

  assert.equal(down("KeyS", 0, { metaKey: true }), true);
  assert.equal(keys.areHeld, false);

  down("KeyW", 1000);
  down("MetaLeft", 1500, { metaKey: true });
  assert.equal(keys.areHeld, false);
  assert.equal(keys.take(5000).ahead, 0.5);
});

test("leaving the page ends what's held", () => {
  const { keys, down, leave } = pageWithKeys();

  down("KeyW", 0);
  leave(500);

  assert.equal(keys.areHeld, false);
  assert.equal(keys.take(5000).ahead, 0.5);
});

test("a drag ends what Shift does, and nothing else", () => {
  const { keys, down, press } = pageWithKeys();
  down("KeyW", 0);
  down("ShiftLeft", 0);

  press(500);

  const { ahead, up } = keys.take(1000);
  assert.deepEqual([ahead, up], [1, -0.5]);
});

test("Space presses the button that has the focus, unless it was clicked", () => {
  for (const type of ["click", "auxclick"]) {
    const { page, keys, down, click } = pageWithKeys();
    const blur = () => {
      page.activeElement = page.body;
    };
    page.activeElement = { ...BUTTON, blur };

    assert.equal(down("Space", 0), true);
    assert.equal(down("ShiftLeft", 0), true);
    assert.equal(keys.areHeld, false);

    click(100, type);
    assert.equal(down("Space", 200), false, type);
    assert.equal(keys.areHeld, true);
  }
});

test("whoever flies is done with the button that has the focus", () => {
  const { page, down } = pageWithKeys();
  let isFocused = true;
  page.activeElement = {
    ...BUTTON,
    blur: () => {
      isFocused = false;
    },
  };

  down("ArrowLeft", 0);

  assert.equal(isFocused, false);
});

test("a list that has the focus keeps the keys that scroll it", () => {
  const { page, keys, down, click } = pageWithKeys();
  page.activeElement = LIST;
  click(0);

  assert.equal(down("ArrowUp", 100), true);
  assert.equal(down("Space", 100), true);
  assert.equal(keys.areHeld, false);
  assert.equal(down("KeyW", 100), false);
  assert.equal(keys.areHeld, true);
});

test("typing into a field never flies the view", () => {
  const { page, keys, down } = pageWithKeys();
  for (const field of [FIELD, focusable("textarea")]) {
    page.activeElement = field;
    assert.equal(down("KeyW", 100), true);
    assert.equal(down("Minus", 100), true);
    assert.equal(keys.areHeld, false);
  }
});
