import assert from "node:assert/strict";
import { test } from "node:test";
import { StopSwitch } from "./stop-switch.ts";
import type { Control, Job, Turtle } from "./turtle.ts";

const FAILED: Job = {
  script: "go_to",
  arguments: {},
  state: "failed",
  problem: "no way",
};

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

test("the button resumes a turtle that goals skip, unless it's busy", () => {
  const { button, show } = switchOf({ isAnswered: true });

  show({ parked: true, job: FAILED });
  assert.equal(button.ariaLabel, "Resume Turtle 5");
  show({ parked: true, job: { ...FAILED, state: "running" } });
  assert.equal(button.ariaLabel, "Stop Turtle 5");
});

test("a press on Stop still stops the turtle if its job has just failed", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { sent, show, press } = switchOf({ isAnswered: true });
  mock.timers.tick(60_000);

  show({ parked: true, job: FAILED });
  mock.timers.tick(300);
  press();
  assert.deepEqual(sent, ["stop"]);
  mock.timers.tick(1000);
  press();
  assert.deepEqual(sent, ["stop", "resume"]);
});

test("what changed before the screen opened doesn't hold up a press", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { stopSwitch, sent, show, press } = switchOf({ isAnswered: true });
  mock.timers.tick(60_000);

  stopSwitch.startAnew();
  show({ parked: true, job: FAILED });
  press();

  assert.deepEqual(sent, ["resume"]);
});

test("a press for one turtle doesn't change what the next one's does", ({
  mock,
}) => {
  mock.timers.enable({ apis: ["Date"] });
  const { stopSwitch, sentTo, show, press } = switchOf({ isAnswered: true });
  show({ stopped: true });
  mock.timers.tick(1000);

  press();
  mock.timers.tick(100);
  stopSwitch.startAnew();
  show({ id: 8 });
  press();

  assert.deepEqual(sentTo, ["resume 5", "stop 8"]);
});

test("a press that fails late names the turtle it was for", async ({
  mock,
}) => {
  mock.method(console, "error", () => {});
  const { button, stopSwitch, show, press } = switchOf({ isAnswered: false });

  press();
  stopSwitch.startAnew();
  show({ id: 8 });
  await new Promise(setImmediate);
  show({ id: 8 });

  assert.equal(stopSwitch.problem, "Stop failed. Run turtles stop 5");
  assert.doesNotMatch(button.dataset.tooltip ?? "", /failed/);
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
  const sentTo: string[] = [];
  const target = Object.assign(new EventTarget(), { dataset: {} });
  const button = target as unknown as HTMLElement;
  const send = async (control: Control, id: number) => {
    sent.push(control);
    sentTo.push(`${control} ${id}`);
    if (!isAnswered) throw new Error("no answer");
    show({ id, stopped: control === "stop" });
  };
  const stopSwitch = new StopSwitch(button, send, () => {});
  const show = (state: Partial<Turtle>) =>
    stopSwitch.show({ id: 5, stopped: false, job: null, ...state } as Turtle);
  show({});
  const press = () => button.dispatchEvent(new Event("click"));
  return { button, stopSwitch, sent, sentTo, show, press };
}
