import type { Answer, SendAnswer, Verdict } from "./answer.ts";
import { arrange, make } from "./elements.ts";
import { IN_A_HURRY_MS } from "./stop-switch.ts";
import {
  calledBy,
  GONE,
  lostAnswer,
  plannedName,
  REPLACED,
  saidOf,
  UNSENT,
  VERDICTS,
} from "./words.ts";
import type { Preview } from "./work-left.ts";

type Row = {
  element: HTMLElement;
  preview: Preview;
  /** Whether it took the place of another one that the page showed. */
  isReplaced: boolean;
  /** Whether its buttons wait until the pointer has left the list. */
  isWaiting: boolean;
  /** Whether its work is off the list. */
  isGone: boolean;
  /** When it last moved, or came to be about something else. */
  changedAt: number;
  isSending: boolean;
  leads: HTMLElement;
  name: HTMLElement;
  status: HTMLElement;
  note: HTMLInputElement;
  verdicts: HTMLElement;
  said: HTMLElement;
  notes: HTMLElement;
};

/**
 * The jobs and goals that somebody only asked to see. A click leads to one, and
 * the buttons below it send an agent what to do about it. While the pointer is on
 * the list nothing in it moves, so that a second click in the same place never
 * answers something else.
 */
export class PlannedList {
  private readonly list: HTMLElement;
  private readonly problem: HTMLElement;
  private readonly onPick: (preview: Preview) => void;
  private readonly send: SendAnswer;
  /**
   * By whose work it is, so that a note stays while somebody writes it. One with
   * a note that wasn't sent also stays while its work is off the map.
   */
  private readonly rows = new Map<string, Row>();
  /** The rows in the list, from the top. */
  private shown: readonly Row[] = [];
  private hasPointer = false;
  private previews: readonly Preview[] = [];
  private answers: readonly Answer[] = [];

  constructor(
    list: HTMLElement,
    problem: HTMLElement,
    onPick: (preview: Preview) => void,
    send: SendAnswer,
  ) {
    this.list = list;
    this.problem = problem;
    this.onPick = onPick;
    this.send = send;
    list.addEventListener("mouseenter", () => {
      this.hasPointer = true;
    });
    list.addEventListener("mouseleave", () => {
      this.hasPointer = false;
      for (const row of this.rows.values()) row.isWaiting = false;
      this.draw();
    });
  }

  show(previews: readonly Preview[]): void {
    this.previews = previews;
    this.draw();
  }

  hear(answers: readonly Answer[]): void {
    this.answers = answers;
    this.draw();
  }

  private draw(): void {
    const places = new Map(
      [...this.rows.values()].map((row) => [row, placeOf(row)]),
    );
    this.holdSizes();
    const rows = this.previews.map((preview) => {
      const row = this.rows.get(keyOf(preview)) ?? this.add(preview);
      this.fill(row, preview);
      return row;
    });
    for (const [key, row] of this.rows) {
      if (rows.includes(row)) continue;
      this.takeOff(row);
      if (!row.note.value && !this.hasPointer) this.rows.delete(key);
    }
    const staying = this.hasPointer ? this.shown : [];
    this.shown = [...new Set([...staying, ...rows])];
    arrange(
      this.list,
      this.shown.map(({ element }) => element),
    );
    for (const row of rows) {
      if (placeOf(row) !== places.get(row)) row.changedAt = Date.now();
    }
  }

  /** Under the pointer, new text gets only the room that its row had before. */
  private holdSizes(): void {
    const { list, shown, hasPointer } = this;
    const hold = (element: HTMLElement, side: "width" | "height") => {
      const size = element.getBoundingClientRect()[side];
      element.style[side] = hasPointer ? `${size}px` : "";
    };
    hold(list, "width");
    for (const { element } of shown) hold(element, "height");
  }

  private takeOff(row: Row): void {
    if (row.isGone) return;
    row.isGone = true;
    row.element.inert = true;
    row.verdicts.hidden = true;
    row.said.textContent = GONE;
    row.notes.textContent = "";
    if (row.note.value && !row.isSending) {
      this.problem.textContent = lostAnswer(row.preview, UNSENT);
    }
  }

  private fill(row: Row, preview: Preview): void {
    if (preview.id !== row.preview.id) {
      row.preview = preview;
      row.isReplaced = true;
      row.isWaiting = this.hasPointer;
      row.changedAt = Date.now();
    }
    row.isGone = false;
    row.element.inert = false;
    const answers = this.answers.filter((one) => one.preview === preview.id);
    const work = calledBy({ ...preview, script: preview.name });
    row.name.textContent = plannedName(preview);
    row.status.textContent = `${work}, not started`;
    const isSettled = answers.some(({ verdict }) => verdict);
    const hasNoButtons = isSettled || row.isWaiting;
    if (hasNoButtons && row.verdicts.contains(document.activeElement)) {
      row.leads.focus();
    }
    row.verdicts.hidden = hasNoButtons;
    const said = saidOf(answers) || (row.isReplaced ? REPLACED : "");
    // The same words again would be read out again.
    if (said !== row.said.textContent) row.said.textContent = said;
    const note = answers.findLast(({ note }) => note)?.note;
    row.notes.textContent = note ? `"${note}"` : "";
  }

  private add(preview: Preview): Row {
    const name = make("span", "");
    const status = make("span", "status");
    const leads = make("button", "planned-row", name, status);
    leads.dataset.tooltip = "Click to see all of it";
    leads.dataset.tooltipSide = "beside";
    leads.addEventListener("click", () => this.onPick(row.preview));

    const note = make("input", "note") as HTMLInputElement;
    note.placeholder = "Add a note...";
    note.dataset.tooltip = "It goes with any answer, or by itself";
    note.dataset.tooltipSide = "beside";
    note.ariaLabel = `Note about ${plannedName(preview)}`;
    note.autocomplete = "off";
    note.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.isComposing) this.answer(row, null);
      if (event.key !== "Escape") return;
      event.stopPropagation(); // the turtle's screen stays open
      note.blur();
    });
    const sendNote = button("Send", "Send only the note");
    sendNote.addEventListener("click", () => this.answer(row, null));
    const verdicts = make("div", "verdicts");
    for (const verdict of Object.keys(VERDICTS) as Verdict[]) {
      const [says, then] = VERDICTS[verdict];
      const press = button(says, `${says}\n${then}`);
      press.addEventListener("click", () => this.answer(row, verdict));
      verdicts.append(press);
    }
    const said = make("p", "said");
    said.role = "status";
    const notes = make("p", "notes");
    const element = make(
      "li",
      "",
      leads,
      make("div", "note-line", note, sendNote),
      verdicts,
      said,
      notes,
    );
    const row: Row = {
      element,
      preview,
      isReplaced: false,
      isWaiting: false,
      isGone: false,
      changedAt: Date.now(),
      isSending: false,
      leads,
      name,
      status,
      note,
      verdicts,
      said,
      notes,
    };
    this.rows.set(keyOf(preview), row);
    return row;
  }

  /**
   * Sends an answer with what the note says. A press right after the row moved
   * or changed was for what stood there before, so it does nothing.
   */
  private async answer(row: Row, verdict: Verdict | null): Promise<void> {
    const { preview, note } = row;
    const { value } = note;
    if (Date.now() - row.changedAt <= IN_A_HURRY_MS || row.isSending) return;
    if (!verdict && !value.trim()) {
      note.focus();
      return;
    }
    this.problem.textContent = "";
    row.isSending = true;
    try {
      const answer = { preview: preview.id, verdict, note: value };
      const refusal = await this.send(answer);
      if (refusal) this.problem.textContent = lostAnswer(preview, refusal);
      else if (note.value === value) note.value = "";
    } catch (problem) {
      console.error(problem);
      this.problem.textContent = lostAnswer(preview);
    } finally {
      row.isSending = false;
    }
  }
}

function button(says: string, tooltip: string): HTMLElement {
  const element = make("button", "answer-button", says);
  element.dataset.tooltip = tooltip;
  element.dataset.tooltipSide = "beside";
  return element;
}

/** Where it is on the screen, since a list that scrolls or gets wider moves it too. */
function placeOf({ element }: Row): string {
  const { left, top, width } = element.getBoundingClientRect();
  return `${left} ${top} ${width}`;
}

/** The control server shows at most one job for each turtle, and each goal once. */
function keyOf({ turtle, name }: Preview): string {
  return `${turtle ?? name}`;
}
