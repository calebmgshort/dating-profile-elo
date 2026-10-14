// Mirrors the plain Glicko-1 part of backend/app/elo.py. Keep the two in
// sync — this copy exists only so the welcome-page demo can rank photos
// without a server. The demo has a single voter, so it doesn't need the
// backend's voter-aware update (update_ratings_voter_aware).

export const STARTING_ELO = 1500.0;
export const INITIAL_RATING_DEVIATION = 350.0;
export const CONFIDENCE_INTERVAL_STD_DEVS = 1.96;

const LOGISTIC_RATE = Math.log(10) / 400;

function impactFactor(ratingDeviation: number): number {
  return 1 / Math.sqrt(1 + (3 * LOGISTIC_RATE ** 2 * ratingDeviation ** 2) / Math.PI ** 2);
}

export function expectedScore(
  rating: number,
  opponentRating: number,
  opponentRatingDeviation: number,
): number {
  const impact = impactFactor(opponentRatingDeviation);
  return 1 / (1 + 10 ** ((-impact * (rating - opponentRating)) / 400));
}

function updateOneSide(
  rating: number,
  ratingDeviation: number,
  opponentRating: number,
  opponentRatingDeviation: number,
  actualScore: number,
): [number, number] {
  const impact = impactFactor(opponentRatingDeviation);
  const predictedScore = expectedScore(rating, opponentRating, opponentRatingDeviation);

  const variance = 1 / (LOGISTIC_RATE ** 2 * impact ** 2 * predictedScore * (1 - predictedScore));

  const newRatingDeviation = Math.sqrt(1 / (1 / ratingDeviation ** 2 + 1 / variance));
  const newRating =
    rating + LOGISTIC_RATE * newRatingDeviation ** 2 * impact * (actualScore - predictedScore);
  return [newRating, newRatingDeviation];
}

export function updateRatings(
  winnerRating: number,
  winnerRatingDeviation: number,
  loserRating: number,
  loserRatingDeviation: number,
): [number, number, number, number] {
  const [newWinnerRating, newWinnerRd] = updateOneSide(
    winnerRating, winnerRatingDeviation, loserRating, loserRatingDeviation, 1.0,
  );
  const [newLoserRating, newLoserRd] = updateOneSide(
    loserRating, loserRatingDeviation, winnerRating, winnerRatingDeviation, 0.0,
  );
  return [newWinnerRating, newWinnerRd, newLoserRating, newLoserRd];
}

export function updateRatingsDraw(
  ratingA: number,
  ratingDeviationA: number,
  ratingB: number,
  ratingDeviationB: number,
): [number, number, number, number] {
  const [newARating, newARd] = updateOneSide(ratingA, ratingDeviationA, ratingB, ratingDeviationB, 0.5);
  const [newBRating, newBRd] = updateOneSide(ratingB, ratingDeviationB, ratingA, ratingDeviationA, 0.5);
  return [newARating, newARd, newBRating, newBRd];
}

export function confidenceMargin(ratingDeviation: number): number {
  return CONFIDENCE_INTERVAL_STD_DEVS * ratingDeviation;
}
