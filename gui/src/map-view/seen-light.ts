import type { BlockShapes } from "../block-shapes.ts";
import type { Region } from "../region.ts";
import type { SeenWorld, Sight } from "../seen-world.ts";
import { type Position, plus, SEA_LEVEL, SIDES } from "../world.ts";
import { LightKinds, MOST_LIGHT } from "./light-kinds.ts";
import {
  BACK,
  type Channel,
  DOWN,
  isAtEdge,
  LAMPS,
  type LightSection,
  LightSections,
  NOWHERE,
  PLACES,
  placeOf,
  SKY,
  skyBeyond,
  stepped,
  UP,
  WATER,
} from "./light-sections.ts";

const LAYER = 256;
const LAST = 15;
const MOST_WATER = 255;

/** What there is of light in a place, from 0 to 15, and how much water over it. */
export type Light = { lamps: number; sky: number; water: number };

/** Places to go on from, each with how bright it is, or was. */
class Queue {
  readonly sections: LightSection[] = [];
  readonly places: number[] = [];
  readonly levels: number[] = [];

  get length(): number {
    return this.places.length;
  }

  add(section: LightSection, place: number, level: number): void {
    this.sections.push(section);
    this.places.push(place);
    this.levels.push(level);
  }
}

/**
 * How bright each place is that the turtles have seen, by the game's own rules.
 * Light from blocks loses a level with every step. Daylight loses none as long as
 * it falls straight down through open air, and spreads from there like the rest.
 *
 * No turtle sees the sky. So a place that none has looked at is dark rock below
 * sea level and under any solid block, and open air everywhere else.
 */
export class SeenLight {
  private readonly seen: Pick<SeenWorld, "blockAt">;
  private readonly kinds: LightKinds;
  private readonly sections = new LightSections();
  private readonly touched: LightSection[] = [];
  private pending: Position[] = [];
  private isLit = false;

  constructor(seen: Pick<SeenWorld, "blockAt">, shapes: BlockShapes) {
    this.seen = seen;
    this.kinds = new LightKinds(shapes);
  }

  changed(position: Position): void {
    this.pending.push(position);
  }

  /** Brings the light up to date, and returns where it's not what it was. */
  settle(): Region[] {
    if (this.pending.length === 0) return [];
    const changes = this.pending;
    this.pending = [];
    if (!this.isLit) {
      this.lightAll(changes);
      this.isLit = true;
      return [];
    }

    const { lights, waters } = this.take(changes);
    this.relight(LAMPS, lights);
    this.relight(SKY, lights);
    waters.sections.forEach((section, i) => {
      this.measureWater(section, waters.places[i] ?? 0);
    });
    const regions = this.touched.flatMap(whereChanged);
    for (const section of this.touched) section.before = undefined;
    this.touched.length = 0;
    return regions;
  }

  /** The light in a place, or what would come in if that were open. */
  at(position: Position): Light {
    return this.around(position).in(position);
  }

  /** What to read the light from in a section of 16 blocks, and just around it. */
  around(position: Position): LightAround {
    return new LightAround(this.sections, this.kinds, position);
  }

  /** The first time, going through each column once is much quicker. */
  private lightAll(changes: readonly Position[]): void {
    const lamps = new Queue();
    const { dims, gives, isSolid } = this.kinds;
    for (const position of changes) {
      const sight = this.seen.blockAt(position) ?? null;
      const kind = this.kinds.of(sight);
      const section = this.sections.around(position);
      const place = placeOf(position);
      section.sights[place] = sight;
      section.kinds[place] = kind;
      const glow = gives[kind] ?? 0;
      if (glow > 0) {
        section.levels[LAMPS][place] = glow;
        lamps.add(section, place, glow);
      }
      if (isSolid[kind] && position.y >= SEA_LEVEL) {
        const { highest } = section.column;
        const at = place % LAYER;
        highest[at] = Math.max(highest[at] ?? NOWHERE, position.y);
      }
    }
    for (const { highest, sections } of this.sections.columns.values()) {
      highest.forEach((top, at) => {
        for (let y = top - 1; y >= SEA_LEVEL; y--) {
          const kinds = sections.get(y >> 4)?.kinds;
          const place = at + (y & LAST) * LAYER;
          if (kinds?.[place] === LightKinds.UNSEEN_AIR) {
            kinds[place] = LightKinds.UNSEEN;
          }
        }
      });
      this.fallInto(sections);
    }
    this.spread(LAMPS, lamps);

    const sky = new Queue();
    for (const { sections } of this.sections.columns.values()) {
      for (const section of sections.values()) {
        const { beside, kinds, levels } = section;
        const isAtRim = beside.some((other) => !other);
        for (let place = 0; place < PLACES; place++) {
          const level = levels[SKY][place] ?? 0;
          if (level === MOST_LIGHT) {
            if (this.canSpread(section, place)) sky.add(section, place, level);
          } else if (isAtRim && dims[kinds[place] ?? 0] !== MOST_LIGHT) {
            const flowsIn = this.flowsInto(SKY, section, place);
            if (flowsIn <= level) continue;
            levels[SKY][place] = flowsIn;
            sky.add(section, place, flowsIn);
          }
        }
      }
    }
    this.spread(SKY, sky);
  }

  /** Lets the sky fall straight down a column, and measures its water. */
  private fallInto(sections: ReadonlyMap<number, LightSection>): void {
    const { dims, isWater } = this.kinds;
    const sky = new Uint8Array(LAYER);
    const water = new Uint8Array(LAYER);
    const over = new Uint16Array(LAYER);
    let next = Infinity;
    for (const high of [...sections.keys()].sort((a, b) => b - a)) {
      const { kinds, levels } = sections.get(high) as LightSection;
      if (high !== next) {
        const isOpen = skyBeyond((high + 1) * 16) > 0;
        sky.fill(isOpen ? MOST_LIGHT : 0);
        over.fill(isOpen ? LightKinds.UNSEEN_AIR : LightKinds.UNSEEN);
        water.fill(0);
      }
      next = high - 1;
      for (let place = PLACES - 1; place >= 0; place--) {
        const at = place % LAYER;
        const kind = kinds[place] ?? 0;
        const above = over[at] ?? 0;
        const falls =
          sky[at] === MOST_LIGHT &&
          dims[kind] === 0 &&
          this.kinds.isOpenBetween(above, kind, DOWN);
        sky[at] = falls ? MOST_LIGHT : 0;
        water[at] = isWater[above]
          ? Math.min((water[at] ?? 0) + 1, MOST_WATER)
          : 0;
        over[at] = kind;
        levels[SKY][place] = sky[at] ?? 0;
        levels[WATER][place] = water[at] ?? 0;
      }
    }
  }

  /** Whether a place in full daylight has one beside it that could get some. */
  private canSpread(section: LightSection, place: number): boolean {
    for (let direction = 1; direction < SIDES.length; direction++) {
      const next = isAtEdge(place, direction)
        ? section.beside[direction]
        : section;
      if (!next) continue;
      const there = stepped(place, direction);
      const isDim = (next.levels[SKY][there] ?? 0) < MOST_LIGHT - 1;
      const kind = next.kinds[there] ?? 0;
      if (isDim && this.kinds.dims[kind] !== MOST_LIGHT) return true;
    }
    return false;
  }

  /** Writes down what changed, and returns the places where that matters. */
  private take(changes: readonly Position[]): { lights: Queue; waters: Queue } {
    const [lights, waters] = [new Queue(), new Queue()];
    const { isSolid, isWater } = this.kinds;
    for (const position of changes) {
      const section = this.sections.around(position);
      const place = placeOf(position);
      const before = section.kinds[place] ?? 0;
      const sight = this.seen.blockAt(position) ?? null;
      const kind = this.kinds.of(sight);
      section.sights[place] = sight;
      if (kind === before) continue;
      section.kinds[place] = kind;
      if (!this.kinds.areAlike(before, kind)) lights.add(section, place, 0);
      if (isWater[before] !== isWater[kind]) waters.add(section, place, 0);
      if (position.y >= SEA_LEVEL) {
        this.coverOrOpen(section, position, isSolid[kind] === true, lights);
      }
    }
    return { lights, waters };
  }

  /** What a turtle hasn't seen under a solid block is rock, and else open air. */
  private coverOrOpen(
    { column: { highest, sections } }: LightSection,
    position: Position,
    isSolid: boolean,
    changed: Queue,
  ): void {
    const at = placeOf(position) % LAYER;
    const top = highest[at] ?? NOWHERE;
    const isNewTop = isSolid && position.y > top;
    const wasTop = !isSolid && position.y === top;
    if (!isNewTop && !wasTop) return;

    const [from, to] = isNewTop
      ? [LightKinds.UNSEEN_AIR, LightKinds.UNSEEN]
      : [LightKinds.UNSEEN, LightKinds.UNSEEN_AIR];
    highest[at] = isNewTop ? position.y : NOWHERE;
    for (let y = position.y - 1; y >= SEA_LEVEL; y--) {
      const section = sections.get(y >> 4);
      const place = at + (y & LAST) * LAYER;
      const kind = section?.kinds[place] ?? 0;
      if (this.kinds.isSolid[kind]) {
        if (wasTop) highest[at] = y;
        return;
      }
      if (!section || kind !== from) continue;
      section.kinds[place] = to;
      changed.add(section, place, 0);
    }
  }

  /**
   * Takes away all the light that came through some places, and then lets in what
   * still gets there from the places around.
   */
  private relight(channel: Channel, { sections, places }: Queue): void {
    const dark = new Queue();
    const darken = (section: LightSection, place: number) => {
      dark.add(section, place, section.levels[channel][place] ?? 0);
      this.set(channel, section, place, 0);
    };
    sections.forEach((section, i) => {
      darken(section, places[i] ?? 0);
    });
    for (let i = 0; i < dark.length; i++) {
      const section = dark.sections[i] as LightSection;
      const place = dark.places[i] ?? 0;
      const level = dark.levels[i] ?? 0;
      for (let direction = 0; direction < SIDES.length; direction++) {
        const next = isAtEdge(place, direction)
          ? section.beside[direction]
          : section;
        if (!next) continue;
        const there = stepped(place, direction);
        const nextLevel = next.levels[channel][there] ?? 0;
        const isFallen =
          channel === SKY && direction === DOWN && level === MOST_LIGHT;
        const cameFromHere = nextLevel < level || isFallen;
        if (nextLevel > 0 && cameFromHere) darken(next, there);
      }
    }

    const bright = new Queue();
    dark.sections.forEach((section, i) => {
      const place = dark.places[i] ?? 0;
      const own = channel === LAMPS ? this.kinds.gives : [];
      const glow = own[section.kinds[place] ?? 0] ?? 0;
      const level = Math.max(glow, this.flowsInto(channel, section, place));
      if (level <= (section.levels[channel][place] ?? 0)) return;
      this.set(channel, section, place, level);
      bright.add(section, place, level);
    });
    this.spread(channel, bright);
  }

  private spread(channel: Channel, queue: Queue): void {
    for (let i = 0; i < queue.length; i++) {
      const section = queue.sections[i] as LightSection;
      const place = queue.places[i] ?? 0;
      const level = queue.levels[i] ?? 0;
      // It got brighter since, and went on from there.
      if (section.levels[channel][place] !== level) continue;
      const kind = section.kinds[place] ?? 0;
      for (let direction = 0; direction < SIDES.length; direction++) {
        const isAcross = isAtEdge(place, direction);
        const next = isAcross
          ? (section.beside[direction] ??
            this.reachBeyond(channel, section, place, direction, level))
          : section;
        if (!next) continue;
        const there = stepped(place, direction);
        const passes = this.passes(
          channel,
          level,
          kind,
          next.kinds[there] ?? 0,
          direction,
        );
        if (passes <= (next.levels[channel][there] ?? 0)) continue;
        this.set(channel, next, there, passes);
        queue.add(next, there, passes);
      }
    }
  }

  /** The section that a lamp shines into, where nothing was seen until now. */
  private reachBeyond(
    channel: Channel,
    { origin }: LightSection,
    place: number,
    direction: number,
    level: number,
  ): LightSection | undefined {
    if (channel === SKY || level === 1) return undefined;
    const from = plus(origin, {
      x: place & LAST,
      y: place >> 8,
      z: (place >> 4) & LAST,
    });
    const next = plus(from, SIDES[direction] as Position);
    return skyBeyond(next.y) > 0 ? this.sections.around(next) : undefined;
  }

  /** The most light that gets into a place from any side. */
  private flowsInto(
    channel: Channel,
    section: LightSection,
    place: number,
  ): number {
    const kind = section.kinds[place] ?? 0;
    let most = 0;
    for (let direction = 0; direction < SIDES.length; direction++) {
      const from = isAtEdge(place, direction)
        ? section.beside[direction]
        : section;
      const there = stepped(place, direction);
      const y = section.origin.y + (place >> 8) + Number(direction === UP);
      const beyond = channel === SKY && direction !== DOWN ? skyBeyond(y) : 0;
      const level = from ? (from.levels[channel][there] ?? 0) : beyond;
      if (level <= most) continue;
      const passes = this.passes(
        channel,
        level,
        from?.kinds[there] ?? LightKinds.UNSEEN_AIR,
        kind,
        BACK[direction] ?? 0,
      );
      most = Math.max(most, passes);
    }
    return most;
  }

  /** How bright a place gets from one beside it, if light goes in a direction. */
  private passes(
    channel: Channel,
    level: number,
    from: number,
    to: number,
    direction: number,
  ): number {
    const dims = this.kinds.dims[to] ?? 0;
    const isFalling =
      channel === SKY &&
      direction === DOWN &&
      level === MOST_LIGHT &&
      dims === 0;
    const left = isFalling ? level : level - Math.max(dims, 1);
    if (left <= 0) return 0;
    return this.kinds.isOpenBetween(from, to, direction) ? left : 0;
  }

  private measureWater(from: LightSection, at: number): void {
    const { isWater } = this.kinds;
    let [section, place] = [from, at];
    for (;;) {
      const isWet = isWater[section.kinds[place] ?? 0];
      const own = section.levels[WATER][place] ?? 0;
      const over = isWet ? Math.min(own + 1, MOST_WATER) : 0;
      const below = isAtEdge(place, DOWN) ? section.beside[DOWN] : section;
      place = stepped(place, DOWN);
      if (!below || below.levels[WATER][place] === over) return;
      section = below;
      this.touch(section);
      section.levels[WATER][place] = over;
    }
  }

  private set(
    channel: Channel,
    section: LightSection,
    place: number,
    level: number,
  ): void {
    if (this.isLit) this.touch(section);
    section.levels[channel][place] = level;
  }

  private touch(section: LightSection): void {
    if (section.before) return;
    const [lamps, sky, water] = section.levels;
    section.before = [lamps.slice(), sky.slice(), water.slice()];
    this.touched.push(section);
  }
}

/** The box around every place in a section where something is different now. */
function whereChanged({ origin, levels, before }: LightSection): Region[] {
  const [low, high] = [
    { x: LAST, y: LAST, z: LAST },
    { x: -1, y: -1, z: -1 },
  ];
  levels.forEach((now, i) => {
    const then = before?.[i];
    for (let place = 0; place < PLACES; place++) {
      if (now[place] === then?.[place]) continue;
      const [x, y, z] = [place & LAST, place >> 8, (place >> 4) & LAST];
      [low.x, low.y, low.z] = [
        Math.min(low.x, x),
        Math.min(low.y, y),
        Math.min(low.z, z),
      ];
      [high.x, high.y, high.z] = [
        Math.max(high.x, x),
        Math.max(high.y, y),
        Math.max(high.z, z),
      ];
    }
  });
  if (high.x < 0) return [];
  return [{ low: plus(origin, low), high: plus(origin, high) }];
}

/** The blocks and the light in a section and around it, looked up by number. */
export class LightAround {
  private readonly near: readonly (LightSection | undefined)[];
  private readonly kinds: LightKinds;
  private readonly origin: Position;

  constructor(sections: LightSections, kinds: LightKinds, position: Position) {
    this.kinds = kinds;
    const [x, y, z] = [
      position.x & ~LAST,
      position.y & ~LAST,
      position.z & ~LAST,
    ];
    this.origin = { x, y, z };
    const near: (LightSection | undefined)[] = [];
    for (const up of [-16, 0, 16])
      for (const south of [-16, 0, 16])
        for (const east of [-16, 0, 16]) {
          near.push(sections.at(x + east, y + up, z + south));
        }
    this.near = near;
  }

  /** What the turtles had seen in a place when the light was last settled. */
  blockAt({ x, y, z }: Position): Sight {
    return this.sectionWith(x, y, z)?.sights[placeOf({ x, y, z })];
  }

  /** The light in a place, or what would come in if that were open. */
  in(place: Position): Light {
    const light = this.packedAt(place);
    return unpacked(light === DARK ? this.packedInto(place) : light);
  }

  /** The same as one number, which `lampsIn`, `skyIn`, and `waterIn` read. */
  packedIn(place: Position): number {
    const light = this.packedAt(place);
    return light === DARK ? this.packedInto(place) : light;
  }

  /** The light in a place as one number, or DARK if it's so full that none gets in. */
  packedAt({ x, y, z }: Position): number {
    const section = this.sectionWith(x, y, z);
    if (!section) {
      const sky = skyBeyond(y);
      return sky > 0 ? sky << 4 : DARK;
    }
    const place = placeOf({ x, y, z });
    const { kinds, levels } = section;
    if (this.kinds.dims[kinds[place] ?? 0] === MOST_LIGHT) return DARK;
    return (
      (levels[LAMPS][place] ?? 0) |
      ((levels[SKY][place] ?? 0) << 4) |
      ((levels[WATER][place] ?? 0) << 8)
    );
  }

  /** Whether the block in a place gives light. */
  glowsAt({ x, y, z }: Position): boolean {
    const kinds = this.sectionWith(x, y, z)?.kinds;
    const kind = kinds?.[placeOf({ x, y, z })] ?? 0;
    return (this.kinds.gives[kind] ?? 0) > 0;
  }

  /** What would come into a place from around it. */
  private packedInto(place: Position): number {
    let [lamps, sky, water] = [1, 1, 0];
    for (const side of SIDES) {
      const from = plus(place, side);
      const light = this.packedAt(from);
      if (light === DARK) continue;
      lamps = Math.max(lamps, lampsIn(light));
      sky = Math.max(sky, skyIn(light));
      water = Math.max(water, waterIn(light));
    }
    return (lamps - 1) | ((sky - 1) << 4) | (water << 8);
  }

  private sectionWith(
    x: number,
    y: number,
    z: number,
  ): LightSection | undefined {
    const { origin } = this;
    const east = ((x - origin.x) >> 4) + 1;
    const up = ((y - origin.y) >> 4) + 1;
    const south = ((z - origin.z) >> 4) + 1;
    return this.near[east + 3 * (south + 3 * up)];
  }
}

/** No light gets into such a place, so its own level says nothing. */
export const DARK = -1;

export const lampsIn = (light: number) => light & 15;
export const skyIn = (light: number) => (light >> 4) & 15;
export const waterIn = (light: number) => light >> 8;

function unpacked(light: number): Light {
  return { lamps: lampsIn(light), sky: skyIn(light), water: waterIn(light) };
}
