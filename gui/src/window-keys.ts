import { isPlainPress } from "./shortcuts.ts";

/** Something over the map that a key opens, and that same key closes again. */
export type KeyWindow = {
  /** The key by its place on the keyboard, such as `KeyE`. */
  code: string;
  element: HTMLElement;
  /** Called right after it opened. */
  onOpen: () => void;
};

/** Keeps at most one of the windows open, and closes it with Escape too. */
export class WindowKeys {
  private readonly windows: readonly KeyWindow[];
  private readonly buttons = new Map<KeyWindow, HTMLElement>();

  constructor(page: Document, windows: readonly KeyWindow[]) {
    this.windows = windows;
    page.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && this.opened) {
        event.stopImmediatePropagation(); // the turtle's screen stays open
        this.close();
      }
      if (!isPlainPress(event)) return;
      const window = windows.find(({ code }) => code === event.code);
      if (!window) return;
      event.preventDefault(); // the letter doesn't belong in its search
      this.toggle(window);
    });
    for (const { element } of windows) {
      element
        .querySelector(".close")
        ?.addEventListener("click", () => this.close());
    }
  }

  /** Has a button do what the key does. */
  connect(code: string, button: HTMLElement): void {
    const window = this.windows.find((window) => window.code === code);
    if (!window) return;
    this.buttons.set(window, button);
    button.ariaExpanded = "false";
    button.addEventListener("click", () => this.toggle(window));
  }

  private get opened(): KeyWindow | undefined {
    return this.windows.find(({ element }) => !element.inert);
  }

  private toggle(window: KeyWindow): void {
    const isOpen = window === this.opened;
    this.close();
    if (isOpen) return;
    window.element.inert = false;
    this.mark(window, true);
    window.onOpen();
  }

  private close(): void {
    const { opened } = this;
    if (!opened) return;
    opened.element.inert = true;
    this.mark(opened, false);
  }

  private mark(window: KeyWindow, isOpen: boolean): void {
    const button = this.buttons.get(window);
    if (button) button.ariaExpanded = `${isOpen}`;
  }
}
