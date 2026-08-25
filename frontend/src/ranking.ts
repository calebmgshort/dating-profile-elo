import type { Photo } from "./api";

const MASK_BELOW_TOP_PERCENT = 50;

export interface RankedPhoto extends Photo {
  rank: number;
  topPercent: number;
  masked: boolean;
}

export function rankPhotos(photos: Photo[]): RankedPhoto[] {
  const sorted = [...photos].sort((a, b) => b.elo - a.elo);
  const total = sorted.length;

  const ranks = sorted.map((photo, index) =>
    index > 0 && photo.elo === sorted[index - 1].elo ? -1 : index + 1,
  );
  for (let i = 0; i < ranks.length; i++) {
    if (ranks[i] === -1) ranks[i] = ranks[i - 1];
  }

  return sorted.map((photo, index) => {
    const rank = ranks[index];
    const topPercent = Math.ceil((rank / total) * 100);
    return { ...photo, rank, topPercent, masked: topPercent > MASK_BELOW_TOP_PERCENT };
  });
}
