export const API_URL: string =
  (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

export interface Photo {
  id: string;
  filename: string;
  content_type: string;
  elo: number;
  rating_deviation: number;
  games_played: number;
  created_at: string;
}

export interface Comparison {
  id: string;
  winner_id: string;
  loser_id: string;
  winner_elo_before: number;
  loser_elo_before: number;
  winner_elo_after: number;
  loser_elo_after: number;
  winner_rd_before: number;
  loser_rd_before: number;
  winner_rd_after: number;
  loser_rd_after: number;
  created_at: string;
}

export interface ComparisonPair {
  photo_a: Photo;
  photo_b: Photo;
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message =
      (body && typeof body === "object" && "detail" in body
        ? String((body as { detail?: unknown }).detail)
        : null) ?? response.statusText;
    throw new ApiError(response.status, message);
  }
  return response.json() as Promise<T>;
}

export function photoImageUrl(photoId: string): string {
  return `${API_URL}/photos/${photoId}/image`;
}

export function uploadPhoto(file: File): Promise<Photo> {
  const formData = new FormData();
  formData.append("file", file);
  return request<Photo>("/photos", { method: "POST", body: formData });
}

export function listPhotos(): Promise<Photo[]> {
  return request<Photo[]>("/photos");
}

export function getNextComparison(): Promise<ComparisonPair> {
  return request<ComparisonPair>("/comparisons/next");
}

export function submitComparison(winnerId: string, loserId: string): Promise<Comparison> {
  return request<Comparison>("/comparisons", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ winner_id: winnerId, loser_id: loserId }),
  });
}
