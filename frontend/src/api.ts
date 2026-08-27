export const API_URL: string =
  (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

const TOKEN_STORAGE_KEY = "authToken";

let authToken: string | null = localStorage.getItem(TOKEN_STORAGE_KEY);

export function getAuthToken(): string | null {
  return authToken;
}

export function setAuthToken(token: string | null): void {
  authToken = token;
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export interface User {
  id: string;
  email: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Photo {
  id: string;
  filename: string;
  content_type: string;
  owner_id: string | null;
  is_public: boolean;
  elo: number;
  rating_deviation: number;
  games_played: number;
  created_at: string;
}

export interface RankedPhoto extends Photo {
  rank: number;
  total_photos: number;
  rank_best: number;
  rank_worst: number;
  global_min_elo: number;
  global_max_elo: number;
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
  draw: boolean;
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
  const headers = new Headers(init?.headers);
  if (authToken) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }
  const response = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message =
      (body && typeof body === "object" && "detail" in body
        ? String((body as { detail?: unknown }).detail)
        : null) ?? response.statusText;
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export function photoImageUrl(photoId: string): string {
  return `${API_URL}/photos/${photoId}/image`;
}

export function uploadPhoto(file: File, isPublic: boolean): Promise<Photo> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("is_public", String(isPublic));
  return request<Photo>("/photos", { method: "POST", body: formData });
}

export function setPhotoVisibility(photoId: string, isPublic: boolean): Promise<Photo> {
  return request<Photo>(`/photos/${photoId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ is_public: isPublic }),
  });
}

export function deletePhoto(photoId: string): Promise<void> {
  return request<void>(`/photos/${photoId}`, { method: "DELETE" });
}

export function listPhotos(): Promise<RankedPhoto[]> {
  return request<RankedPhoto[]>("/photos");
}

export function getNextComparison(): Promise<ComparisonPair> {
  return request<ComparisonPair>("/comparisons/next");
}

export function submitComparison(
  winnerId: string,
  loserId: string,
  draw = false,
): Promise<Comparison> {
  return request<Comparison>("/comparisons", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ winner_id: winnerId, loser_id: loserId, draw }),
  });
}

export function signup(email: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function login(email: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
}

export function getCurrentUser(): Promise<User> {
  return request<User>("/auth/me");
}
