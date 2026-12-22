/** Has what happens on something over the map happen to the map as well. */
export function handOn(
  types: readonly string[],
  from: EventTarget,
  map: EventTarget,
): void {
  const passOn = (event: Event) => {
    const Kind = event.constructor as typeof Event;
    const isLeftAlone = map.dispatchEvent(new Kind(event.type, event));
    if (!isLeftAlone) event.preventDefault();
  };
  for (const type of types) {
    from.addEventListener(type, passOn, { passive: false });
  }
}
