import type { When } from "../../src/block-rules.ts";
import type { Joins } from "../../src/seamless.ts";
import { type Json, withNamespace } from "./pack.ts";
import { bitsOf } from "./seamless.ts";

const PLACES = [
  "top",
  "right",
  "bottom",
  "left",
  "top_right",
  "bottom_right",
  "bottom_left",
  "top_left",
];
const NOTHING: Joins = { any: [] };

/** One of Fusion's or Athena's rules, or several of which one has to hold. */
export function joinsFrom(rule: Json): Joins {
  if (Array.isArray(rule)) return anyOf(rule.map(joinsFrom));
  const parts = rule?.predicates ?? [];
  switch (rule?.type?.replace("fusion:", "")) {
    case "or":
      return anyOf(parts.map(joinsFrom));
    case "and":
      return everyOf(parts.map(joinsFrom));
    case "not":
      return { not: joinsFrom(rule.predicate) };
    case "is_same_block":
    // Which blocks have a tag is in files that nothing here reads.
    case "tag":
      return { same: [] };
    case "is_same_state":
      return "same state";
    case "match_block":
    case "match_state":
      return anyOf(
        [rule.blocks ?? rule.block].flat().map((block: string) => ({
          block: withNamespace(block),
          ...(rule.properties && { when: whenIn(rule.properties) }),
        })),
      );
    case "is_direction":
      return { toward: bitsOf(rule.directions, PLACES) };
    default:
      return NOTHING;
  }
}

function whenIn(properties: Json): When {
  return Object.fromEntries(
    Object.entries(properties).map(([name, value]) => [
      name,
      [value].flat().join("|"),
    ]),
  );
}

function anyOf(rules: readonly Joins[]): Joins {
  const parts = rules.flatMap((rule) =>
    typeof rule === "object" && "any" in rule ? rule.any : [rule],
  );
  return parts.length === 1 ? (parts[0] as Joins) : { any: parts };
}

function everyOf(rules: readonly Joins[]): Joins {
  if (rules.some(isNever)) return NOTHING;
  return rules.length === 1 ? (rules[0] as Joins) : { every: rules };
}

export function isNever(joins: Joins): boolean {
  return typeof joins === "object" && "any" in joins && joins.any.length === 0;
}
