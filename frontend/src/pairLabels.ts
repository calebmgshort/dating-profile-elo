import type { ProfileCardData } from "./api";

/** What the voting page calls the two profiles in a pair: A and B, on every
 *  screen size. The vote buttons, the switch in the phone's full-screen view
 *  and the line after a vote all say so. */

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

/** The line after a vote: `picked` is the index of the profile picked, or
 *  null for a tie. */
export function pickedLine(names: [string, string] | null, picked: 0 | 1 | null): string {
  if (picked === null) return "You called it a tie";
  return `You picked ${names ? names[picked] : LETTERS[picked]}`;
}

/** A card's heading: name and age. */
export function profileHeading(profile: Pick<ProfileCardData, "display_name" | "age">): string {
  const name = profile.display_name || "Unnamed";
  return profile.age ? `${name}, ${profile.age}` : name;
}
