import assert from "node:assert/strict";
import { test } from "node:test";
import { StopSwitch } from "./stop-switch.ts";
import type { Control, Turtle } from "./turtle.ts";

test("the button that stops a turtle resumes it once it's stopped", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { button, sent, press } = switchOf({ isAnswered: true });

  press();
  assert.equal(button.ariaLabel, "Resume Turtle 5");
  mock.timers.tick(1000);
  press();
  assert.equal(button.ariaLabel, "Stop Turtle 5");
  assert.deepEqual(sent, ["stop", "resume"]);
});

test("presses in a hurry all do what the first one did", ({ mock }) => {
  mock.timers.enable({ apis: ["Date"] });
  const { button, sent, press } = switchOf({ isAnswered: true });

  for (let i = 0; i < 4; i++) {
    press();
    mock.timers.tick(300);
  }
  assert.deepEqual(sent, ["stop", "stop", "stop", "stop"]);
  assert.equal(button.ariaLabel, "Resume Turtle 5");
});

test("a press that failed can be repeated at once", async ({ mock }) => {
  mock.method(console, "error", () => {});
  const { stopSwitch, sent, press } = switchOf({ isAnswered: false });

  press();
  await new Promise(setImmediate);
  assert.equal(stopSwitch.problem, "Stop failed. Run turtles stop 5");
  press();
  assert.equal(stopSwitch.problem, "");
  assert.deepEqual(sent, ["stop", "stop"]);
});

/** A switch for turtle 5, and a control server that does what it's told or not. */
function switchOf({ isAnswered }: { isAnswered: boolean }) {
  const sent: Control[] = [];
  const turtle = (stopped: boolean) =>
    ({ id: 5, stopped, job: null }) as Turtle;
  const target = Object.assign(new EventTarget(), { dataset: {} });
  const button = target as unknown as HTMLElement;
  const send = async (control: Control) => {
    sent.push(control);
    if (!isAnswered) throw new Error("no answer");
    stopSwitch.show(turtle(control === "stop"));
  };
  const stopSwitch = new StopSwitch(button, send, () => {});
  stopSwitch.show(turtle(false));
  const press = () => button.dispatchEvent(new Event("click"));
  return { button, stopSwitch, sent, press };
}
