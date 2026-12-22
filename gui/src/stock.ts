import { clockOf, nameOf } from "./words.ts";

/** What the storage held when a turtle counted it. */
export type Stock = {
  counts: Readonly<Record<string, number>>;
  /** How many more items fit, if the storage tells that. */
  room: number | null;
  turtle: number;
  counted: Date;
};

/** A build that the map shows, such as a draft, and what it takes. */
export type Build = {
  id: string;
  name: string;
  /** The items for every block that isn't there yet. */
  needed: Readonly<Record<string, number>>;
  /** What somebody has to bring, since turtles can't make it from the storage. */
  toGather: Readonly<Record<string, number>>;
};

export type Storage = {
  now: Stock | null;
  before: Stock | null;
  builds: readonly Build[];
};

/** An item in the storage, and how many came or went since another count. */
export type Held = { id: string; count: number; change: number };

const A_STACK = 64;

/** Every item that one of two counts has, with the most of them first. */
export function heldIn(now: Stock, before: Stock | null): Held[] {
  const ids = new Set(Object.keys({ ...now.counts, ...before?.counts }));
  return [...ids]
    .map((id) => {
      const count = now.counts[id] ?? 0;
      const change = before ? count - (before.counts[id] ?? 0) : 0;
      return { id, count, change };
    })
    .sort((a, b) => b.count - a.count || (a.id < b.id ? -1 : 1));
}

/** What came and what went, with the biggest change first. */
export function changedOf(all: readonly Held[]): Held[] {
  return all
    .filter(({ change }) => change !== 0)
    .sort((a, b) => Math.abs(b.change) - Math.abs(a.change));
}

/** Short enough for a slot, such as "12k". */
export function shortCount(count: number): string {
  if (Math.abs(count) < 10_000) return `${count}`;
  if (Math.abs(count) < 1_000_000) return `${Math.trunc(count / 1000)}k`;
  return `${Math.trunc(count / 100_000) / 10}M`;
}

/** Also in stacks, since that's how a person carries them. */
export function inStacks(count: number): string {
  const total = count.toLocaleString();
  const [stacks, rest] = [Math.floor(count / A_STACK), count % A_STACK];
  if (stacks === 0) return total;
  const whole = `${stacks.toLocaleString()} stack${stacks === 1 ? "" : "s"}`;
  return `${total} (${whole}${rest > 0 ? ` and ${rest}` : ""})`;
}

export function signed(change: number, short = false): string {
  const size = Math.abs(change);
  const told = short ? shortCount(size) : size.toLocaleString();
  return `${change < 0 ? "-" : "+"}${told}`;
}

/** What to say where there's no item to show, for a search or since a time. */
export function noneOf(asked: string, since?: string): string {
  if (asked) return `Nothing here is called "${asked}"`;
  return since ? `Nothing came or went since ${since}` : "The storage is empty";
}

/** How full it is, and how old that is. */
export function aboutStock({ counts, room, turtle, counted }: Stock): string {
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0);
  const left = room === null ? "" : `, room for ${room.toLocaleString()} more`;
  const who = nameOf({ id: turtle });
  return `${total.toLocaleString()} items${left}. ${who} counted at ${clockOf(counted)}`;
}
