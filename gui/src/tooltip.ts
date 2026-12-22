const FROM_POINTER_PX = 24;
const FROM_THING_PX = 12;

/**
 * Names what's under the pointer, as the game does over a slot. It's to the
 * right of the pointer, unless it doesn't fit there or the thing asks for left.
 * A thing that should stay readable asks to have it beside itself, or beside the
 * row that it's in.
 */
export class Tooltip {
  private readonly element: HTMLElement;
  private pointer: { x: number; y: number } | undefined;

  constructor(element: HTMLElement) {
    this.element = element;
    const page = document.documentElement;
    const follow = ({ clientX: x, clientY: y }: PointerEvent) => {
      this.pointer = { x, y };
      this.refresh();
    };
    page.addEventListener("pointermove", follow);
    // Also when the thing under a still pointer goes away, such as with Escape.
    page.addEventListener("pointerover", follow);
    page.addEventListener("pointerleave", () => {
      this.pointer = undefined;
      this.refresh();
    });
  }

  /** Keeps up with a page that changes under a pointer that's still. */
  refresh(): void {
    const { element, pointer } = this;
    const under = pointer && document.elementFromPoint(pointer.x, pointer.y);
    const named = under?.closest<HTMLElement>("[data-tooltip]");
    element.hidden = !named;
    if (!pointer || !named) return;

    element.textContent = named.dataset.tooltip ?? "";
    const { offsetWidth: width, offsetHeight: height } = element;
    const side = named.dataset.tooltipSide;
    const right =
      side === "beside"
        ? (named.closest("li") ?? named).getBoundingClientRect().right +
          FROM_THING_PX
        : pointer.x + FROM_POINTER_PX;
    const left = pointer.x - FROM_POINTER_PX - width;
    const fitsRight = right + width < window.innerWidth;
    const goesLeft = side === "left" && left >= 0;
    const x = fitsRight && !goesLeft ? right : Math.max(left, 0);
    const above = Math.max(pointer.y - FROM_POINTER_PX, 0);
    const y = Math.min(above, window.innerHeight - height);
    element.style.translate = `${x}px ${y}px`;
  }
}
