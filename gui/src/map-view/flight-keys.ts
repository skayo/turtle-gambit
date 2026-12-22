import { isField } from "../shortcuts.ts";
import type { Flight } from "./viewpoint.ts";

// By their places on the keyboard, as in the game, and not by their letters.
const KEYS: Record<string, readonly [way: keyof Flight, sign: 1 | -1]> = {
  KeyW: ["ahead", 1],
  KeyS: ["ahead", -1],
  KeyD: ["right", 1],
  KeyA: ["right", -1],
  Space: ["up", 1],
  ShiftLeft: ["up", -1],
  ArrowRight: ["lookRight", 1],
  ArrowLeft: ["lookRight", -1],
  ArrowUp: ["lookUp", 1],
  ArrowDown: ["lookUp", -1],
  Equal: ["closer", 1],
  Minus: ["closer", -1],
};

const STILL: Flight = {
  ahead: 0,
  right: 0,
  up: 0,
  lookRight: 0,
  lookUp: 0,
  closer: 0,
};

/** The keys that fly the view, most of them as in spectator mode. */
export class FlightKeys {
  private readonly page: Document;
  private readonly heldSince = new Map<string, number>();
  private flown: Flight = { ...STILL };

  constructor(page: Document, onPress: () => void) {
    this.page = page;
    page.addEventListener("keydown", (event) => {
      const { code, timeStamp } = event;
      if (event.metaKey || event.ctrlKey || event.altKey) {
        // A Mac never tells that a key was let go while Command was held.
        this.releaseAll(timeStamp);
      } else if (code in KEYS && !this.isTaken(code)) {
        event.preventDefault();
        this.focused?.blur();
        if (!this.heldSince.has(code)) this.heldSince.set(code, timeStamp);
        onPress();
      }
    });
    page.addEventListener("keyup", ({ code, timeStamp }) =>
      this.release(code, timeStamp),
    );
    page.defaultView?.addEventListener("blur", ({ timeStamp }) =>
      this.releaseAll(timeStamp),
    );
    // With Shift held, a drag moves the view, and shouldn't sink it too.
    page.addEventListener("pointerdown", ({ timeStamp }) =>
      this.release("ShiftLeft", timeStamp),
    );
    // A clicked button keeps the focus, and flying up would press it again. That
    // would resume a turtle that was just stopped. A drag with the right button
    // that starts on a turtle's name ends with such a click too.
    const giveUpButton = ({ detail }: MouseEvent) => {
      const isByPointer = detail > 0;
      if (isByPointer && this.focused?.matches("button")) this.focused.blur();
    };
    page.addEventListener("click", giveUpButton);
    page.addEventListener("auxclick", giveUpButton);
  }

  get areHeld(): boolean {
    return this.heldSince.size > 0;
  }

  /** How long the view was flown each way since the last time. */
  take(now: number): Flight {
    for (const code of this.heldSince.keys()) {
      this.count(code, now);
      this.heldSince.set(code, now);
    }
    const { flown } = this;
    this.flown = { ...STILL };
    return flown;
  }

  private release(code: string, at: number): void {
    this.count(code, at);
    this.heldSince.delete(code);
  }

  private releaseAll(at: number): void {
    for (const code of this.heldSince.keys()) this.release(code, at);
  }

  private count(code: string, until: number): void {
    const since = this.heldSince.get(code);
    const key = KEYS[code];
    if (since === undefined || !key) return;
    const [way, sign] = key;
    this.flown[way] += (sign * Math.max(until - since, 0)) / 1000;
  }

  /** Whether a key does something already for what has the focus. */
  private isTaken(code: string): boolean {
    const { focused } = this;
    if (!focused) return false;
    if (isField(focused)) return true;
    const scrolls = code.startsWith("Arrow") && !focused.matches("button");
    const goesBack = code === "ShiftLeft"; // with Tab
    return scrolls || goesBack || code === "Space";
  }

  private get focused(): HTMLElement | undefined {
    const { activeElement, body } = this.page;
    return activeElement && activeElement !== body
      ? (activeElement as HTMLElement)
      : undefined;
  }
}
