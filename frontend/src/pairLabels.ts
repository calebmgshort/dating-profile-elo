import type { ProfileCardData } from "./api";

/** What the voting page calls the two profiles in a pair. On a phone, where
 *  they're small and side by side, they're A and B; the vote buttons, the
 *  switch in the full-screen view and the line after a vote all say so. */

type Named = Pick<ProfileCardData, "display_name">;

export const LETTERS = ["A", "B"] as const;

/** Each letter's color, as palette paths. */
export const SIDE_COLORS = ["primary", "secondary"] as const;

/** The pair's names, or null when they wouldn't tell the two apart
 *  (versions of one profile share a name). */
export function pairNames(a: Named, b: Named): [string, string] | null {
  const names: [string, string] = [a.display_name.trim(), b.display_name.trim()];
  if (!names[0] || !names[1] || names[0].toLowerCase() === names[1].toLowerCase()) return null;
  return names;
}

/** The pick button under a full-size card. */
export function pickLabel(names: [string, string] | null, index: 0 | 1): string {
  return names ? `Pick ${names[index]}` : "Pick this one";
}

/** The line after a vote, beside its Undo: `picked` is the index of the
 *  profile picked, or null for a tie. `lettered`: the pair was
 *  shown as A and B. */
export function pickedLine(names: [string, string] | null, picked: 0 | 1 | null, lettered = false): string {
  if (picked === null) return lettered ? "You called it a tie" : "You couldn't decide";
  if (names) return `You picked ${names[picked]}`;
  if (lettered) return `You picked ${LETTERS[picked]}`;
  return `You picked the ${picked === 0 ? "first" : "second"} one`;
}

/** A card's heading: name and age. */
export function profileHeading(profile: Pick<ProfileCardData, "display_name" | "age">): string {
  const name = profile.display_name || "Unnamed";
  return profile.age ? `${name}, ${profile.age}` : name;
}
