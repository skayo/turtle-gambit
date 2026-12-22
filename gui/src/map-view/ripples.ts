import {
  DataTexture,
  LinearFilter,
  LinearMipmapLinearFilter,
  RepeatWrapping,
} from "three";

const ACROSS = 256;
const WAVES = 56;
const LONGEST_MOVE_MS = 100;

/**
 * Small waves on the water. They move on only as far as a tenth of a second would
 * bring them each time that the map is drawn, so they never jump after a pause,
 * and nothing is drawn for them alone.
 */
export class Ripples {
  readonly uniforms = {
    ripples: { value: pictureOfWaves() },
    /** How many seconds they've moved for so far. */
    rippled: { value: 0 },
  };
  private movedAt: number | undefined;

  /** Takes the time in milliseconds. While that stays the same, they stand still. */
  moveTo(now: number): void {
    const passed = Math.min(now - (this.movedAt ?? now), LONGEST_MOVE_MS);
    this.movedAt = now;
    this.uniforms.rippled.value += Math.max(passed, 0) / 1000;
  }
}

/**
 * A picture that fits onto itself on all sides. It holds how the water leans to
 * the east and to the south, and how far it bulges, each from 0 to 1.
 */
function pictureOfWaves(): DataTexture {
  let seed = 7;
  const random = () => {
    seed = (seed * 48271) % 2147483647; // as good as random
    return seed / 2147483647;
  };
  const waves = Array.from({ length: WAVES }, () => {
    const [turn, length] = [random() * 2 * Math.PI, 2 + 14 * random() ** 1.6];
    // Whole numbers of waves, so that the picture's sides fit.
    const x = Math.round(Math.cos(turn) * length);
    const z = Math.round(Math.sin(turn) * length);
    const size = Math.hypot(x, z);
    return { x, z, size, high: 1 / (size + 1) ** 1.3, at: random() * 7 };
  });
  const steepest = Math.sqrt(
    waves.reduce((sum, { size, high }) => sum + (size * high) ** 2, 0),
  );
  const roundest = Math.sqrt(
    waves.reduce((sum, { size, high }) => sum + (size ** 2 * high) ** 2, 0),
  );
  const pixels = new Uint8Array(ACROSS * ACROSS * 4);
  for (let row = 0; row < ACROSS; row++)
    for (let column = 0; column < ACROSS; column++) {
      let [east, south, bulge] = [0, 0, 0];
      for (const { x, z, size, high, at } of waves) {
        const share = (x * column + z * row) / ACROSS;
        const angle = share * 2 * Math.PI + at;
        east += x * high * Math.cos(angle);
        south += z * high * Math.cos(angle);
        bulge += size ** 2 * high * Math.sin(angle);
      }
      const values = [east / steepest, south / steepest, bulge / roundest];
      const shown = values.map((value) => 127.5 + (value / 2.5) * 127.5);
      pixels.set([...shown, 255], (row * ACROSS + column) * 4);
    }
  const picture = new DataTexture(pixels, ACROSS, ACROSS);
  picture.wrapS = RepeatWrapping;
  picture.wrapT = RepeatWrapping;
  picture.magFilter = LinearFilter;
  // From afar the waves average out, instead of flickering.
  picture.minFilter = LinearMipmapLinearFilter;
  picture.generateMipmaps = true;
  picture.anisotropy = 8;
  picture.needsUpdate = true;
  return picture;
}

/** GLSL for how the waves shape a place. It needs SUN_AT and the uniforms of Ripples. */
export const RIPPLES = /* glsl */ `
  uniform sampler2D ripples;
  uniform float rippled;

  // How the water leans to the east and to the south.
  vec2 leanAt(vec2 place) {
    vec2 wide = texture(ripples, place / 23.0 + rippled * vec2(0.011, 0.006)).xy;
    vec2 small = texture(ripples, place.yx / 9.0 + rippled * vec2(-0.016, 0.021)).yx;
    return (wide + small - 1.0);
  }

  // How much light the waves gather on the ground under them, around 0.
  float dancingAt(vec2 place) {
    float one = texture(ripples, place / 13.0 + rippled * vec2(0.013, 0.009)).z;
    float other = texture(ripples, place.yx / 9.0 - rippled * vec2(0.012, 0.017)).z;
    float bright = 1.0 - abs(one + other - 1.0) * 3.2;
    return pow(max(bright, 0.0), 3.0) - 0.22;
  }

  // How much brighter the waves make a place under so many blocks of water, by
  // the way that sunlight takes from the surface. There's less of it in the deep.
  float dancingUnder(vec3 place, float depth) {
    vec2 along = TOWARD_SUN.xz / (TOWARD_SUN.y + 0.6);
    return dancingAt(place.xz - along * place.y) * 0.55 * exp(-depth / 12.0);
  }
`;
