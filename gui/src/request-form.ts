import type { Selected } from "./map-view/map-view.ts";
import type { Box, Size } from "./map-view/viewpoint.ts";
import type { SendRequest } from "./request.ts";
import { overlap } from "./screen-place.ts";
import { LOST_REQUEST } from "./words.ts";

/** With the five lines of text that it shows at most, and what's under it. */
const TALLEST_PX = 144;

/**
 * Where somebody writes what they want at the block that they selected. What's
 * in the field stays until it's sent, also while another block is selected.
 */
export class RequestForm {
  private readonly form: HTMLElement;
  private readonly field: HTMLTextAreaElement;
  private readonly send: SendRequest;
  private readonly onClose: () => void;
  private readonly onSent: () => void;
  private selected: Selected | undefined;
  private isSending = false;

  constructor(
    form: HTMLElement,
    send: SendRequest,
    onClose: () => void,
    onSent: () => void,
  ) {
    this.form = form;
    this.field = this.part("textarea");
    this.send = send;
    this.onClose = onClose;
    this.onSent = onSent;
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      this.submit();
    });
    this.part(".close").addEventListener("click", onClose);
    this.field.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        this.submit();
      }
      if (event.key !== "Escape") return;
      event.stopPropagation(); // the block stays selected
      this.field.blur();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !this.selected) return;
      event.stopImmediatePropagation(); // the turtle's screen stays open
      onClose();
    });
  }

  /** Opens for a block, or closes if there's none. */
  show(selected: Selected | undefined): void {
    this.selected = selected;
    this.form.inert = !selected;
    this.problem = "";
    if (!selected) return;
    const { position, name, note } = selected;
    const { x, y, z } = position;
    this.part(".name").textContent = name;
    const place = [`${x} ${y} ${z}`, note].filter(Boolean).join(", ");
    this.part(".place").textContent = place;
  }

  focus(): void {
    this.field.focus();
  }

  /**
   * Stands at the bottom of the window, in the middle. Only if a turtle's screen
   * would cover it there, it stands in the part that the screen leaves clear.
   */
  placeIn({ width, height }: Size, cover: Box | undefined, clear: Box): void {
    this.standIn({ left: 0, top: 0, right: width, bottom: height });
    const half = this.form.offsetWidth / 2;
    const own = {
      left: width / 2 - half,
      top: height - TALLEST_PX,
      right: width / 2 + half,
      bottom: height,
    };
    if (cover && overlap(cover, own)) this.standIn(clear);
  }

  private standIn({ left, right, bottom }: Box): void {
    this.form.style.left = `${(left + right) / 2}px`;
    this.form.style.top = `${bottom}px`;
    this.form.style.setProperty("--room", `${right - left}px`);
  }

  private async submit(): Promise<void> {
    const { field, selected } = this;
    const { value } = field;
    if (!selected || this.isSending) return;
    if (!value.trim()) {
      field.focus();
      return;
    }
    this.problem = "";
    this.isSending = true;
    try {
      await this.send(selected.position, value);
      if (field.value === value) field.value = "";
      if (this.selected === selected) {
        field.blur();
        this.onClose();
      }
      this.onSent();
    } catch (problem) {
      console.error(problem);
      this.problem = LOST_REQUEST;
    } finally {
      this.isSending = false;
    }
  }

  private set problem(words: string) {
    this.part(".trouble").textContent = words;
  }

  private part<T extends HTMLElement>(selector: string): T {
    return this.form.querySelector(selector) as T;
  }
}
