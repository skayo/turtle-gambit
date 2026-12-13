const FONTS = { Minecraft: "minecraft.otf", Terminal: "terminal.otf" };

/**
 * Loads the fonts that `npm run textures` makes. Without them, the page is in a
 * font of the system's.
 */
export async function loadFonts(): Promise<void> {
  await Promise.all(
    Object.entries(FONTS).map(async ([family, file]) => {
      const response = await fetch(`/textures/${file}`);
      const type = response.headers.get("content-type") ?? "";
      if (!response.ok || type.includes("html")) return;
      const font = new FontFace(family, await response.arrayBuffer());
      document.fonts.add(await font.load());
    }),
  );
}
