import type { Profile, Ranking } from "./api";

const MASK_BELOW_TOP_PERCENT = 50;

export interface DisplayRank {
  topPercent: number;
  topPercentBest: number;
  topPercentWorst: number;
  masked: boolean;
}

// rank/total_profiles come from the backend, computed over every rated
// profile in the system (not just the ones this viewer is allowed to see), so
// a private profile ranked above a public one still pushes the public
// profile's number down.
export function displayRank(ranking: Ranking): DisplayRank {
  const topPercent = Math.ceil((ranking.rank / ranking.total_profiles) * 100);
  return {
    topPercent,
    topPercentBest: Math.ceil((ranking.rank_best / ranking.total_profiles) * 100),
    topPercentWorst: Math.ceil((ranking.rank_worst / ranking.total_profiles) * 100),
    masked: topPercent > MASK_BELOW_TOP_PERCENT,
  };
}

// The rank/percentile line, or undefined when there's nothing to rank
// against yet. The bottom half is masked rather than spelled out.
export function rankLabel(profile: Profile): string | undefined {
  const { ranking } = profile;
  if (!ranking || ranking.total_profiles < 2) return undefined;
  const display = displayRank(ranking);
  return display.masked
    ? "Bottom 50%"
    : `Rank #${ranking.rank} of ${ranking.total_profiles} · Top ${display.topPercent}%`;
}
