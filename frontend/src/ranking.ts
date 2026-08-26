import type { RankedPhoto } from "./api";

const MASK_BELOW_TOP_PERCENT = 50;

export interface DisplayPhoto extends RankedPhoto {
  topPercent: number;
  topPercentBest: number;
  topPercentWorst: number;
  masked: boolean;
}

// rank/total_photos come from the backend, computed over every photo in the
// system (not just the ones this viewer is allowed to see), so a private
// photo ranked above a public one still pushes the public photo's number down.
export function withDisplayRank(photos: RankedPhoto[]): DisplayPhoto[] {
  return photos.map((photo) => {
    const topPercent = Math.ceil((photo.rank / photo.total_photos) * 100);
    const topPercentBest = Math.ceil((photo.rank_best / photo.total_photos) * 100);
    const topPercentWorst = Math.ceil((photo.rank_worst / photo.total_photos) * 100);
    return {
      ...photo,
      topPercent,
      topPercentBest,
      topPercentWorst,
      masked: topPercent > MASK_BELOW_TOP_PERCENT,
    };
  });
}
