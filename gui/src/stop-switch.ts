import type { Control, Turtle } from "./turtle.ts";
import { effectOf, failureOf, labelOf } from "./words.ts";

const IN_A_HURRY_MS = 500;

/** The button that stops a turtle, and resumes it once it's stopped. */
export class StopSwitch {
  private readonly button: HTMLElement;
  private readonly send: (control: Control, id: number) => Promise<void>;
  private readonly onChange: () => void;
  private turtle: Turtle | undefined;
  private pressed: Control = "stop";
  private pressedAt = -Infinity;
  private failed: Control | undefined;

  constructor(
    button: HTMLElement,
    send: (control: Control, id: number) => Promise<void>,
    onChange: () => void,
  ) {
    this.button = button;
    this.send = send;
    this.onChange = onChange;
    button.addEventListener("click", () => this.press());
  }

  show(turtle: Turtle): void {
    const { button } = this;
    const control = controlFor(turtle);
    this.turtle = turtle;
    if (this.failed !== control) this.forgetFailure();

    const label = labelOf(control, turtle);
    const note = this.problem || effectOf(control, turtle);
    button.dataset.control = control;
    button.ariaLabel = label;
    button.dataset.tooltip = note ? `${label}\n${note}` : label;
  }

  /** What to do about the last press, if nothing came of it. */
  get problem(): string {
    const { failed, turtle } = this;
    return failed && turtle ? failureOf(failed, turtle) : "";
  }

  forgetFailure(): void {
    this.failed = undefined;
  }

  private async press(): Promise<void> {
    const { turtle } = this;
    if (!turtle) return;
    // Presses in quick succession all do what the first one did, since nobody who
    // presses Stop twice in a hurry wants the turtle to go on.
    const now = Date.now();
    if (now - this.pressedAt > IN_A_HURRY_MS) this.pressed = controlFor(turtle);
    this.pressedAt = now;

    const control = this.pressed;
    this.forgetFailure();
    this.onChange();
    try {
      await this.send(control, turtle.id);
    } catch (problem) {
      console.error(problem);
      this.failed = control;
      this.onChange();
    }
  }
}

function controlFor({ stopped }: Turtle): Control {
  return stopped ? "resume" : "stop";
}
