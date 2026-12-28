import type { ProfileCardData } from "./api";

/** What the flip button calls the other profile: its name, unless that
 *  wouldn't say which one it is (versions of one profile share a name). */
export function flipLabel(
  shown: Pick<ProfileCardData, "display_name">,
  other: Pick<ProfileCardData, "display_name">,
): string {
  const name = other.display_name.trim();
  if (!name || name.toLowerCase() === shown.display_name.trim().toLowerCase()) return "Flip to other";
  return `Flip to ${name}`;
}

/** Where a part of the card sits on screen, to put the other card's there. */
export interface Place {
  section: string;
  top: number;
}

/** The part of the card to hold still in a flip: the first whose top is on
 *  screen, or else the last, which must be the one being read. Sections are
 *  in page order. */
export function placeToKeep(sections: Place[]): Place | null {
  return sections.find((s) => s.top >= 0) ?? sections[sections.length - 1] ?? null;
}
