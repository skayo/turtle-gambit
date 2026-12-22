import assert from "node:assert/strict";
import { test } from "node:test";
import type { Box } from "./map-view/viewpoint.ts";
import { RequestForm } from "./request-form.ts";
import type { Position } from "./world.ts";

const LAVA = { position: { x: 1, y: 64, z: -2 }, name: "Lava", note: "" };
const WATER = { position: { x: 5, y: 62, z: 0 }, name: "Water", note: "" };

/** As much of an element as the form needs. */
class Part extends EventTarget {
  textContent = "";
  value = "";
  inert = true;
  offsetWidth = 480;
  style = {
    left: "",
    top: "",
    setProperty(): void {},
  };
  focus(): void {}
  blur(): void {}
}

function openForm(
  send: (position: Position, text: string) => Promise<void>,
  page = new EventTarget(),
) {
  Object.assign(globalThis, { document: page });
  const parts = new Map<string, Part>();
  const part = (selector: string) => {
    const found = parts.get(selector) ?? new Part();
    parts.set(selector, found);
    return found;
  };
  const element = Object.assign(new Part(), { querySelector: part });
  const form: RequestForm = new RequestForm(
    element as unknown as HTMLElement,
    send,
    () => form.show(undefined),
    () => {},
  );
  form.show(LAVA);
  const field = part("textarea");
  const submit = async () => {
    element.dispatchEvent(new Event("submit"));
    await new Promise(setImmediate);
  };
  return { element, form, field, submit, trouble: part(".trouble") };
}

test("a request that got lost can be sent again", async ({ mock }) => {
  mock.method(console, "error", () => {});
  const sent: unknown[] = [];
  let isUp = false;
  const { element, field, submit, trouble } = openForm(async (...request) => {
    if (!isUp) throw new Error("The control server restarts");
    sent.push(request);
  });

  field.value = "too low";
  await submit();
  assert.equal(field.value, "too low");
  assert.match(trouble.textContent, /Try again/);
  assert.equal(element.inert, false);

  isUp = true;
  await submit();
  assert.deepEqual(sent, [[LAVA.position, "too low"]]);
  assert.deepEqual([field.value, trouble.textContent], ["", ""]);
  assert.equal(element.inert, true);
});

test("what's in the field stays while another block is selected, or none", () => {
  const { form, field } = openForm(async () => {});
  field.value = "too low";
  form.show(undefined);
  form.show(WATER);
  assert.equal(field.value, "too low");
});

test("a request goes out once, however often somebody sends it", async () => {
  let count = 0;
  const { field, submit } = openForm(async () => {
    count += 1;
    await new Promise(setImmediate);
  });
  await submit(); // there's nothing to send yet
  field.value = "too low";
  await Promise.all([submit(), submit()]);
  assert.equal(count, 1);
});

test("the form stays in the middle unless a turtle's screen would cover it", () => {
  const { element, form } = openForm(async () => {});
  const window = { width: 1728, height: 1000 };
  const standsAt = (cover?: Box) => {
    const { width, height } = window;
    const clear = {
      left: 0,
      top: 0,
      right: cover?.left ?? width,
      bottom: height,
    };
    form.placeIn(window, cover, clear);
    return [element.style.left, element.style.top];
  };
  assert.deepEqual(standsAt(), ["864px", "1000px"]);

  const beside = { left: 1134, top: 287, right: 1720, bottom: 713 };
  assert.deepEqual(standsAt(beside), ["864px", "1000px"]);
  const above = { left: 1000, top: 440, right: 1586, bottom: 866 };
  assert.deepEqual(standsAt(above), ["500px", "1000px"]);
});
