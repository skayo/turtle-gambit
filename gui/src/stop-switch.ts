import type { Control, Turtle } from "./turtle.ts";
import { effectOf, failureOf, labelOf } from "./words.ts";

export const IN_A_HURRY_MS = 500;

/** The button that stops a turtle, and resumes it once it waits for a person. */
export class StopSwitch {
  private readonly button: HTMLElement;
  private readonly send: (control: Control, id: number) => Promise<void>;
  private readonly onChange: () => void;
  private turtle: Turtle | undefined;
  private offered: Control | undefined;
  private meant: Control = "stop";
  private settledAt = -Infinity;
  private failed: { control: Control; turtle: Turtle } | undefined;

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
    const { button, failed } = this;
    const control = controlFor(turtle);
    this.turtle = turtle;
    if (this.offered && this.offered !== control) this.settle();
    this.offered = control;
    const isAboutThis = failed?.turtle.id === turtle.id;
    if (isAboutThis && failed.control !== control) this.failed = undefined;

    const label = labelOf(control, turtle);
    const note = (isAboutThis && this.problem) || effectOf(control, turtle);
    button.dataset.control = control;
    button.ariaLabel = label;
    button.dataset.tooltip = note ? `${label}\n${note}` : label;
  }

  /** What to do about the last press, if nothing came of it. */
  get problem(): string {
    const { failed } = this;
    return failed ? failureOf(failed.control, failed.turtle) : "";
  }

  /**
   * Forgets what the button said and did before it was out of sight, or for
   * another turtle. A press that comes right after is for what it says now.
   */
  startAnew(): void {
    this.offered = undefined;
    this.settledAt = -Infinity;
    this.failed = undefined;
  }

  private async press(): Promise<void> {
    const { turtle } = this;
    if (!turtle) return;
    const control = this.settle();
    this.failed = undefined;
    this.onChange();
    try {
      await this.send(control, turtle.id);
    } catch (problem) {
      console.error(problem);
      this.failed = { control, turtle };
      this.onChange();
    }
  }

  /**
   * Returns what a press does. Right after a press, or after the button changed,
   * that's still what it did before. Nobody who presses Stop twice in a hurry, or
   * just as the turtle's job fails, wants the turtle to go on.
   */
  private settle(): Control {
    const now = Date.now();
    const isInAHurry = now - this.settledAt <= IN_A_HURRY_MS;
    if (!isInAHurry && this.offered) this.meant = this.offered;
    this.settledAt = now;
    return this.meant;
  }
}

function controlFor({ stopped, parked, job }: Turtle): Control {
  const isBusy = job?.state === "running";
  return stopped || (parked && !isBusy) ? "resume" : "stop";
}
