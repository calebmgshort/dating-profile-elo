// The karma and credit rules from GET /karma/rules, fetched once per page
// load and shared, so no number is hard-coded in the frontend.
import { useEffect, useState } from "react";

import { type KarmaRules, getKarmaRules } from "./api";

let cached: Promise<KarmaRules> | null = null;

function loadRules(): Promise<KarmaRules> {
  cached ??= getKarmaRules().catch((err) => {
    cached = null; // try again next time
    throw err;
  });
  return cached;
}

// null until loaded (or if loading failed).
export function useKarmaRules(): KarmaRules | null {
  const [rules, setRules] = useState<KarmaRules | null>(null);
  useEffect(() => {
    let live = true;
    loadRules()
      .then((loaded) => live && setRules(loaded))
      .catch(() => {});
    return () => {
      live = false;
    };
  }, []);
  return rules;
}

// "Each vote you cast earns 1 karma. Each vote a profile receives costs 2
// karma or 1 credit from what you've allocated to it."
export function karmaSummary(rules: KarmaRules): string {
  const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
  return (
    `Each vote you cast earns ${rules.karma_per_vote_cast} karma. Allocate karma or credits to a ` +
    `profile to get it votes: each vote it receives costs ${rules.karma_per_vote_received} karma ` +
    `or ${plural(rules.credits_per_vote_received, "credit")}. Funded profiles are shown to voters ` +
    `first, credits before karma. Karma can fund ${plural(rules.karma_test_limit, "profile")} at a time. ` +
    `A profile pays for at most ${plural(rules.paid_votes_per_voter, "vote")} from any one person, so ` +
    `what you allocate buys votes from different people.`
  );
}
