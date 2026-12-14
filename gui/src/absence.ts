const AWAY_MS = 10 * 60_000;
const BETWEEN_NOTES_MS = 5000;
const NOTE = "last-here";

type Notes = Pick<Storage, "getItem" | "setItem">;

/**
 * Tells once somebody comes back to the page, and since when nobody was there.
 * It goes by the mouse and the keys, since a page can stay open all night.
 */
export class Absence {
  private readonly notes: Notes;
  private readonly onReturn: (since: Date) => void;
  private lastHere: number;
  private noted = 0;

  constructor(
    page: EventTarget,
    notes: Notes,
    onReturn: (since: Date) => void,
  ) {
    this.notes = notes;
    this.onReturn = onReturn;
    this.lastHere = Number(this.read() ?? Date.now());
    for (const sign of ["pointermove", "pointerdown", "keydown", "wheel"]) {
      page.addEventListener(sign, () => this.notice(), { passive: true });
    }
  }

  private notice(): void {
    const { lastHere } = this;
    const now = Date.now();
    this.lastHere = now;
    if (now - this.noted >= BETWEEN_NOTES_MS) {
      this.noted = now;
      this.write(`${now}`);
    }
    if (now - lastHere >= AWAY_MS) this.onReturn(new Date(lastHere));
  }

  // A browser can keep a page from remembering anything.
  private read(): string | null {
    try {
      return this.notes.getItem(NOTE);
    } catch {
      return null;
    }
  }

  private write(text: string): void {
    try {
      this.notes.setItem(NOTE, text);
    } catch {}
  }
}
