import type { ProfileCardData } from "./api";

/** On a phone the voting page shows one of the pair at a time. Swiping left
 *  brings the other forward; swiping right, or the heart, picks the one
 *  showing once both have been seen. These name the two in the header,
 *  the hint and the heart's label. */

type Named = Pick<ProfileCardData, "display_name">;

/** The pair's names, or null when they wouldn't tell the two apart
 *  (versions of one profile share a name). */
export function pairNames(a: Named, b: Named): [string, string] | null {
  const names: [string, string] = [a.display_name.trim(), b.display_name.trim()];
  if (!names[0] || !names[1] || names[0].toLowerCase() === names[1].toLowerCase()) return null;
  return names;
}

/** The header's label for the profile at `index`. */
export function tabLabel(names: [string, string] | null, index: 0 | 1): string {
  return names ? names[index] : index === 0 ? "First" : "Second";
}

/** What the heart does, for screen readers. */
export function pickLabel(names: [string, string] | null, index: 0 | 1): string {
  return names ? `Pick ${names[index]}` : "Pick this one";
}

/** The line under the buttons, saying what to do next. */
export function swipeHint(names: [string, string] | null, index: 0 | 1, seenBoth: boolean): string {
  if (seenBoth) return "Swipe right or tap the heart to pick";
  return names ? `Swipe left to see ${names[index === 0 ? 1 : 0]}` : "Swipe left to see the other one";
}

/** Said when they try to pick before seeing the other one. */
export function seeOtherFirst(names: [string, string] | null, index: 0 | 1): string {
  return names ? `See ${names[index === 0 ? 1 : 0]} first` : "See the other one first";
}

/** The line after a vote, beside its Undo: `picked` is the index of the
 *  profile picked, or null for "can't decide". */
export function pickedLine(names: [string, string] | null, picked: 0 | 1 | null): string {
  if (picked === null) return "You couldn't decide";
  return names ? `You picked ${names[picked]}` : `You picked the ${picked === 0 ? "first" : "second"} one`;
}

/** What letting go of a drag `dx` pixels sideways does. */
export function swipeOutcome(dx: number, threshold: number): "left" | "right" | null {
  if (dx <= -threshold) return "left";
  if (dx >= threshold) return "right";
  return null;
}
