// "Your 12 votes now count": said once, after the response that made held
// votes count (signup, login, confirming the email, saving gender and birth
// date). See HeldVotesMessage, which shows it.

import type { HeldVoteCounts, User } from "./api";
import { dropGuestToken } from "./guest";

const EVENT = "held-votes-counted";

/** Call with the user from any response that may have applied held votes. */
export function announceHeldVotes(user: User | null | undefined): void {
  const counts = user?.held_votes;
  if (!counts) return;
  // Every held vote has been dealt with, so the token has nothing left to hold.
  if (counts.in_review === 0) dropGuestToken();
  window.dispatchEvent(new CustomEvent<HeldVoteCounts>(EVENT, { detail: counts }));
}

export function onHeldVotesCounted(handler: (counts: HeldVoteCounts) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<HeldVoteCounts>).detail);
  window.addEventListener(EVENT, listener);
  return () => window.removeEventListener(EVENT, listener);
}

/** What to say, or null if there's nothing worth saying. */
export function heldVotesMessage(counts: HeldVoteCounts): string | null {
  const parts: string[] = [];
  if (counts.applied > 0) {
    const votes = counts.applied === 1 ? "Your vote now counts" : `Your ${counts.applied} votes now count`;
    parts.push(`${votes}, and you've earned ${counts.applied} karma.`);
  }
  if (counts.in_review > 0) {
    parts.push("Some of your votes are being checked before they count.");
  }
  return parts.length ? parts.join(" ") : null;
}
