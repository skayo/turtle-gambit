const GROUND =
  /stone|slate|tuff|granite|diorite|andesite|dirt|gravel|(^|_)sand|bedrock/;

export function looksLikeGround(block: string): boolean {
  return GROUND.test(block) && !/_ore$|redstone/.test(block);
}

/** A color for a block without a picture, the same one every time. */
export function flatColorOf(id: string): string {
  if (looksLikeGround(id)) return "#8a8a8c";
  let hash = 0;
  for (const letter of id) hash = (hash * 31 + letter.charCodeAt(0)) | 0;
  const hue = Math.abs(hash) % 360;
  return `hsl(${hue}, 60%, 55%)`;
}
