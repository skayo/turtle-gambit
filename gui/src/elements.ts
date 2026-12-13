export function make(
  tag: string,
  className: string,
  ...children: (Node | string)[]
): HTMLElement {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

// Only what changed is swapped in, so text stays selected while the turtle works.
export function refresh(
  list: HTMLElement,
  fresh: readonly HTMLElement[],
): void {
  fresh.forEach((element, i) => {
    const shown = list.children[i];
    if (!shown) list.append(element);
    else if (!shown.isEqualNode(element)) shown.replaceWith(element);
  });
  while (list.children.length > fresh.length) list.lastElementChild?.remove();
}

/** Makes these a list's children, and leaves the ones alone that already are. */
export function arrange(
  list: HTMLElement,
  wanted: readonly HTMLElement[],
): void {
  const staying = new Set<Element>(wanted);
  for (const child of [...list.children]) {
    if (!staying.has(child)) child.remove();
  }
  wanted.forEach((element, i) => {
    const there = list.children[i];
    if (there !== element) list.insertBefore(element, there ?? null);
  });
}
