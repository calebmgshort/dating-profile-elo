import type { ProfileCardData } from "./api";

/** On a phone the voting page shows one of the pair at a time, with a
 *  toggle above to switch. These name the two in that toggle and on the
 *  pick button. */

type Named = Pick<ProfileCardData, "display_name">;

/** The pair's names, or null when they wouldn't tell the two apart
 *  (versions of one profile share a name). */
export function pairNames(a: Named, b: Named): [string, string] | null {
  const names: [string, string] = [a.display_name.trim(), b.display_name.trim()];
  if (!names[0] || !names[1] || names[0].toLowerCase() === names[1].toLowerCase()) return null;
  return names;
}

/** The toggle's label for the profile at `index`. */
export function tabLabel(names: [string, string] | null, index: 0 | 1): string {
  return names ? names[index] : index === 0 ? "First" : "Second";
}

/** The button under the card at `index`: picks it once both have been seen,
 *  and until then switches to the other one. */
export function pickLabel(names: [string, string] | null, index: 0 | 1, seenBoth: boolean): string {
  if (seenBoth) return names ? `Pick ${names[index]}` : "Pick this one";
  return names ? `See ${names[index === 0 ? 1 : 0]} to vote` : "See the other one to vote";
}
