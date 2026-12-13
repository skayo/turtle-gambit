/** How far along a movement is, from 0 to 1. With reduced motion it's done at once. */
export function progressOf(
  startedAt: number,
  durationMs: number,
  now: number,
): number {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return 1;
  return Math.min(Math.max((now - startedAt) / durationMs, 0), 1);
}
