/**
 * Whether a key was pressed by itself, and not for a shortcut of the browser, by
 * being held down, or to type into a field.
 */
export function isPlainPress(event: KeyboardEvent): boolean {
  const isShortcut = event.metaKey || event.ctrlKey || event.altKey;
  return !isShortcut && !event.repeat && !isField(event.target);
}

export function isField(target: unknown): boolean {
  return (
    (target as Partial<Element> | null)?.matches?.("input, textarea") ?? false
  );
}
