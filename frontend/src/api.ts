import { analyticsAllowed, isInternal, touchSession, visitorId } from "./visit";
import { existingGuestToken, guestToken } from "./guest";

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

export type Gender = "male" | "female" | "non-binary";

export const GENDER_LABELS: Record<Gender, string> = {
  male: "Male",
  female: "Female",
  "non-binary": "Non-binary",
};

export interface User {
  id: string;
  email: string;
  // Public name: 3-20 letters, numbers or underscores.
  username: string;
  // Whether we email them about feedback and replies.
  email_notifications: boolean;
  // Clicked the link in the verification email. Until then they can
  // prepare profiles, but not vote, submit one, give feedback or reply.
  email_verified: boolean;
  // Public: their profiles appear on the leaderboard (top half only) and on
  // their page, /u/:username. Private: only they see where they rank.
  is_public: boolean;
  // Listed in the server's ADMIN_EMAILS: sees /admin/reports.
  is_admin: boolean;
  // Who they are, as a voter. Null until they've said.
  gender: Gender | null;
  // ISO date, e.g. "1995-06-15". Null until they've said.
  birth_date: string | null;
  // The wallet: karma is earned by voting, credits bought. Both are spent by
  // allocating them to profiles (allocateVotes).
  karma: number;
  credits: number;
  // Comparisons they've voted on.
  votes_cast: number;
  // Only on the response that made held votes count (see heldVotes.ts).
  held_votes?: HeldVoteCounts | null;
}

// What happened to votes held before the account could vote
// (docs/design/guest-voting.md).
export interface HeldVoteCounts {
  applied: number;
  // Couldn't count: a profile was deleted, it was their own, or they'd
  // already compared the pair.
  dropped: number;
  // Being checked for trolling before they count.
  in_review: number;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

// A deleted profile is never returned, so there's no status for it.
export type ProfileStatus = "draft" | "submitted";

export const STATUS_LABELS: Record<ProfileStatus, string> = {
  draft: "Draft",
  submitted: "Submitted for rating",
};

export interface LibraryPhoto {
  id: string;
  created_at: string;
  // Every profile (any status) this photo is on.
  profile_ids: string[];
  // On a submitted profile: deleting it then only archives it.
  locked: boolean;
}

export interface ProfilePhoto {
  photo_id: string;
  position: number;
  caption: string | null;
}

// The editable card content.
export interface CardFields {
  display_name: string;
  gender: Gender | null;
  age: number | null;
  height_cm: number | null;
  city: string | null;
  relationship_intent: string | null;
  drinking: string | null;
  smoking: string | null;
  kids: string | null;
  religion: string | null;
  politics: string | null;
  languages: string[];
  bio: string;
}

// Exactly what appears on the card - all a voter is shown.
export interface ProfileCardData extends CardFields {
  id: string;
  photos: ProfilePhoto[];
}

export interface Ranking {
  rank: number;
  total_profiles: number;
  rank_best: number;
  rank_worst: number;
  global_min_elo: number;
  global_max_elo: number;
}

export interface Profile extends ProfileCardData {
  // Blank unless the viewer owns the profile.
  label: string;
  is_mine: boolean;
  status: ProfileStatus;
  submitted_at: string | null;
  // The owner's username, for a link to their page: only for public
  // accounts, or for your own profiles.
  owner_username: string | null;
  // Owner only: true when it's a good moment to ask them to make their
  // account public (private, never chosen, a ready top-half result).
  suggest_going_public: boolean;
  // What the owner has allocated to it, and how many votes' worth is left.
  // Owner only: null and 0 for anyone else.
  funding: Currency | null;
  votes_remaining: number;
  elo: number;
  rating_deviation: number;
  games_played: number;
  created_at: string;
  updated_at: string;
  // null for drafts, which aren't rated.
  ranking: Ranking | null;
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
  subject_id: string | null;
  // What the subject's allocation paid for the vote; 0 for a free vote.
  karma_charged: number;
  credits_charged: number;
  response_ms: number | null;
  shown_first_id: string | null;
  created_at: string;
}

export interface ComparisonPair {
  // In display order: profile_a is shown first.
  profile_a: ProfileCardData;
  profile_b: ProfileCardData;
  // Which of the two the vote is for; sent back with the vote.
  subject_id: string;
  voter_karma: number;
  // Set while the voter's votes are held until their account can vote:
  // how many they hold, the most they can, and whether some are being
  // checked. Null otherwise.
  held_votes: number | null;
  max_held_votes: number | null;
  held_for_review: boolean;
}

// The answer to a vote that was held rather than counted.
export interface HeldVote {
  held: true;
  held_votes: number;
}

/** The server's message (backend/app/routers/comparisons.py) when there's no
 *  pair left for this voter. */
export const ALL_PAIRS_COMPARED = "You've already compared every available profile pair";

// The server's answers that the page handles itself (guest voting).
export const GUEST_VOTE_LIMIT = "guest_vote_limit";
export const GUEST_TOKEN_TAKEN = "guest_token_taken";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// The 409 the server answers when gender and birth date are needed and not
// in yet (backend app/about_you.py). The app opens the "Tell us about you"
// dialog on it; see aboutYou.tsx.
const ABOUT_YOU_NEEDED = "about_you_needed";
export const ABOUT_YOU_MESSAGE = "Tell us a little about yourself first.";
let onAboutYouNeeded: (() => void) | null = null;

export function setAboutYouNeededHandler(handler: (() => void) | null) {
  onAboutYouNeeded = handler;
}

async function request<T>(path: string, init?: RequestInit, guest?: string | null): Promise<T> {
  const headers = new Headers(init?.headers);
  if (authToken) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }
  // Names this browser's held votes (guest.ts), where they matter.
  if (guest) {
    headers.set("X-Guest-Token", guest);
  }
  // So events the server records itself (a signup, a vote) join up with the
  // page views and clicks that led to them, if analytics are allowed.
  if (analyticsAllowed()) {
    headers.set("X-Visitor-Id", visitorId());
    headers.set("X-Session-Id", touchSession());
  }
  if (isInternal()) {
    headers.set("X-Analytics-Internal", "1");
  }
  const response = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message =
      (body && typeof body === "object" && "detail" in body
        ? String((body as { detail?: unknown }).detail)
        : null) ?? response.statusText;
    if (response.status === 409 && message === ABOUT_YOU_NEEDED) {
      onAboutYouNeeded?.();
      throw new ApiError(409, ABOUT_YOU_MESSAGE);
    }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

function jsonBody(method: string, body: unknown): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  };
}

// Images need the auth header (draft photos are private), so they're fetched
// rather than pointed at with a plain <img src>.
export async function fetchPhotoObjectUrl(photoId: string): Promise<string> {
  const headers = new Headers();
  if (authToken) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }
  const response = await fetch(`${API_URL}/photos/${photoId}/image`, { headers });
  if (!response.ok) {
    throw new ApiError(response.status, response.statusText);
  }
  return URL.createObjectURL(await response.blob());
}

// ---- photo library ----

/** The part of a photo to keep, in pixels of the image as the browser
 *  shows it (upright, after EXIF orientation). */
export interface PhotoCrop {
  x: number;
  y: number;
  width: number;
  height: number;
}

export function uploadPhoto(file: File, crop?: PhotoCrop): Promise<LibraryPhoto> {
  const formData = new FormData();
  formData.append("file", file);
  if (crop) {
    formData.append("crop_x", String(crop.x));
    formData.append("crop_y", String(crop.y));
    formData.append("crop_width", String(crop.width));
    formData.append("crop_height", String(crop.height));
  }
  return request<LibraryPhoto>("/photos", { method: "POST", body: formData });
}

export function listLibrary(): Promise<LibraryPhoto[]> {
  return request<LibraryPhoto[]>("/photos");
}

export function deletePhoto(photoId: string): Promise<void> {
  return request<void>(`/photos/${photoId}`, { method: "DELETE" });
}

// ---- profiles ----

export function listLeaderboard(): Promise<Profile[]> {
  return request<Profile[]>("/profiles");
}

export function listMyProfiles(): Promise<Profile[]> {
  return request<Profile[]>("/profiles/mine");
}

export function getProfile(profileId: string): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}`);
}

/** A blank label lets the server name it "Profile N". */
export function createProfile(label: string, fields: Partial<CardFields> = {}): Promise<Profile> {
  return request<Profile>("/profiles", jsonBody("POST", { label, ...fields }));
}

export function updateProfile(
  profileId: string,
  update: Partial<CardFields & { label: string }>,
): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}`, jsonBody("PATCH", update));
}

export function setProfilePhotos(
  profileId: string,
  photos: { photo_id: string; caption: string | null }[],
): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}/photos`, jsonBody("PUT", { photos }));
}

export function deleteProfile(profileId: string): Promise<void> {
  return request<void>(`/profiles/${profileId}`, { method: "DELETE" });
}

export function duplicateProfile(profileId: string): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}/duplicate`, { method: "POST" });
}

// Owner only: every version of this profile (what it was duplicated from,
// and what was duplicated from it), oldest first.
export function listVersions(profileId: string): Promise<Profile[]> {
  return request<Profile[]>(`/profiles/${profileId}/versions`);
}

// ---- user pages ----

export interface UserPageProfile {
  card: ProfileCardData;
  submitted_at: string | null;
  // Only for profiles in the top half: what the leaderboard shows for it.
  leaderboard: Profile | null;
}

export interface UserPage {
  // The account's id, which reports point at.
  id: string;
  username: string;
  // The first of the month they joined, e.g. "2026-12-01".
  joined: string;
  // Feedback they've written, and how much of it was marked helpful.
  feedback_written: number;
  feedback_helpful: number;
  // Submitted profiles, newest first.
  profiles: UserPageProfile[];
}

// A public account's page; 404 for a private or unknown one.
export function getUserPage(username: string): Promise<UserPage> {
  return request<UserPage>(`/users/${encodeURIComponent(username)}`);
}

/** With useKarma, all the karma in the wallet goes onto the profile too. */
export function submitProfile(profileId: string, useKarma = false): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}/submit`, jsonBody("POST", { use_karma: useKarma }));
}

// ---- karma and credits ----

export type Currency = "karma" | "credits";

export interface KarmaRules {
  karma_per_vote_cast: number;
  karma_per_vote_received: number;
  credits_per_vote_received: number;
  // null: karma can fund any number of profiles at once.
  karma_test_limit: number | null;
  starting_karma: number;
  // Whether the store offers packs and "Continue to payment". Until the site
  // is big enough for credits to be worth buying, it only explains them and
  // offers an email when they're available.
  checkout_open: boolean;
}

export function getKarmaRules(): Promise<KarmaRules> {
  return request<KarmaRules>("/karma/rules");
}

export function voteCost(rules: KarmaRules, currency: Currency): number {
  return currency === "karma" ? rules.karma_per_vote_received : rules.credits_per_vote_received;
}

// Moves votes' worth of karma or credits from the wallet to the profile.
export function allocateVotes(profileId: string, currency: Currency, votes: number): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}/allocation`, jsonBody("POST", { currency, votes }));
}

// Returns the profile's unspent allocation to the wallet.
export function takeBackVotes(profileId: string): Promise<Profile> {
  return request<Profile>(`/profiles/${profileId}/allocation`, { method: "DELETE" });
}

// How many votes a profile has typically needed to reach a ready result:
// from real profiles once enough have, from the simulator until then.
export interface ResultCost {
  median_votes: number;
  // 4 in 5 results were ready by this many votes.
  p80_votes: number;
  source: "real" | "simulation";
  results_counted: number;
}

export function getResultCost(): Promise<ResultCost> {
  return request<ResultCost>("/karma/result-cost");
}

// ---- the credit store (not selling yet) ----

export interface Pack {
  id: string;
  credits: number;
  price_cents: number;
}

export function getPacks(): Promise<Pack[]> {
  return request<Pack[]>("/store/packs");
}

// "Continue to payment": payments aren't live, so this only records it.
export function recordPurchaseIntent(pack: string, from: string | null): Promise<void> {
  return request<void>("/store/intent", jsonBody("POST", { pack, from }));
}

// "Email me when credits are available", from a pack's checkout or (pack
// null) from the store page while checkout is closed.
export function askForCreditsEmail(pack: string | null): Promise<void> {
  return request<void>("/store/notify", jsonBody("POST", { pack }));
}

// ---- comparisons ----

// asGuest: the voter's votes are held (no account, or one that can't vote
// yet), so send this browser's guest token, making one if needed.
export function getNextComparison(asGuest: boolean): Promise<ComparisonPair> {
  return request<ComparisonPair>("/comparisons/next", undefined, asGuest ? guestToken() : null);
}

export interface VoteDetails {
  draw?: boolean;
  subjectId?: string;
  // Milliseconds from the pair appearing to the vote.
  responseMs?: number;
  shownFirstId?: string;
}

export function submitComparison(
  winnerId: string,
  loserId: string,
  { draw = false, subjectId, responseMs, shownFirstId }: VoteDetails = {},
  asGuest = false,
): Promise<Comparison | HeldVote> {
  return request<Comparison | HeldVote>(
    "/comparisons",
    jsonBody("POST", {
      winner_id: winnerId,
      loser_id: loserId,
      draw,
      subject_id: subjectId,
      response_ms: responseMs,
      shown_first_id: shownFirstId,
    }),
    asGuest ? guestToken() : null,
  );
}

// Take back your latest vote, cast in the last couple of minutes, and get
// its pair back, in the order it was shown. 404 when there's nothing to
// undo; 409 when it's too late (someone else has voted on one of them since).
export function undoComparison(asGuest = false): Promise<ComparisonPair> {
  return request<ComparisonPair>("/comparisons/undo", { method: "POST" }, asGuest ? guestToken() : null);
}

// ---- contact ----

export interface ContactMessage {
  message: string;
  // Only used when logged out; logged-in users are replied to at their own.
  contact_email?: string;
  // The page they came from.
  page?: string;
  // The hidden anti-bot field: always empty from a real person.
  website?: string;
}

export function sendContactMessage(details: ContactMessage): Promise<void> {
  return request<void>("/contact", jsonBody("POST", details));
}

// ---- auth ----

// The whole sign-up form. A username is made up, gender and birth date are
// asked when first needed (aboutYou.tsx), and the rest are defaults.
export interface SignupDetails {
  email: string;
  password: string;
  // "I'm 18 or older and agree to the Terms of use and Privacy policy".
  adult_and_agrees: boolean;
}

// Both send this browser's guest token, if it has one, so votes held
// before signing up become the account's.
export function signup(details: SignupDetails): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/signup", jsonBody("POST", details), existingGuestToken());
}

export function login(email: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  }, existingGuestToken());
}

export function getCurrentUser(): Promise<User> {
  return request<User>("/auth/me");
}

export interface AccountChanges {
  username?: string;
  email_notifications?: boolean;
  is_public?: boolean;
  // Where is_public was chosen, for the metrics.
  source?: "account" | "top_half_question";
  // Asked after signup; once given, they can't change.
  gender?: Gender;
  birth_date?: string;
  // What opened the "Tell us about you" dialog, for the metrics.
  about_you_where?: AboutYouWhere;
}

export type AboutYouWhere = "compare" | "give_feedback" | "new_profile" | "checklist" | "account" | "api";

export function updateAccount(changes: AccountChanges): Promise<User> {
  return request<User>("/auth/me", jsonBody("PATCH", changes));
}

// Emails a reset link if the address has an account. The answer is the
// same either way (docs/design/password-reset.md).
export function forgotPassword(email: string): Promise<void> {
  return request<void>("/auth/forgot-password", jsonBody("POST", { email }));
}

// The link in the reset email: sets the new password and logs in. Every
// other session is logged out.
export function resetPassword(token: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>("/auth/reset-password", jsonBody("POST", { token, password }));
}

// Returns a new login for this browser; every other session is logged out.
export function changePassword(currentPassword: string, newPassword: string): Promise<AuthResponse> {
  return request<AuthResponse>(
    "/auth/change-password",
    jsonBody("POST", { current_password: currentPassword, new_password: newPassword }),
  );
}

// Permanent. The password is asked for again as a safeguard.
export function deleteAccount(password: string): Promise<void> {
  return request<void>("/auth/me", jsonBody("DELETE", { password }));
}

// ---- feedback (docs/design/qualitative-feedback.md, "Feedback") ----

// Said on /how-it-works, the queue's empty state and the feedback pages.
export const FEEDBACK_RULE =
  "Every profile gets feedback. People who give feedback, especially feedback owners find helpful, get feedback on their own profiles sooner.";

export const FEEDBACK_MAX_LENGTH = 2000;

export interface FeedbackEntry {
  id: string;
  profile_id: string;
  // null once removed (the writer deleted their account).
  text: string | null;
  created_at: string;
  edited_at: string | null;
  helpful: boolean;
  // null once the writer's account is deleted.
  writer_username: string | null;
  // Whether to link the writer's name to their page.
  writer_is_public: boolean;
}

export interface FeedbackQueueItem {
  card: ProfileCardData;
  // Whose profile it is; link to their page only if the account is public.
  owner_username: string | null;
  owner_is_public: boolean;
}

// The next profile in the feedback queue; 404 (ApiError) when there's none left.
export function getNextFeedbackProfile(): Promise<FeedbackQueueItem> {
  return request<FeedbackQueueItem>("/feedback/next");
}

export function giveFeedback(
  profileId: string,
  text: string,
  source: "queue" | "compare" = "queue",
): Promise<FeedbackEntry> {
  return request<FeedbackEntry>(`/profiles/${profileId}/feedback`, jsonBody("POST", { text, source }));
}

// Your own feedback, if any, on each of these profiles (the voting page's pair).
export function getMyFeedback(profileIds: string[]): Promise<FeedbackEntry[]> {
  const params = new URLSearchParams();
  profileIds.forEach((id) => params.append("profile_ids", id));
  return request<FeedbackEntry[]>(`/feedback/mine?${params}`);
}

// The queue won't show it again for a week.
export function skipFeedbackProfile(profileId: string): Promise<void> {
  return request<void>("/feedback/skip", jsonBody("POST", { profile_id: profileId }));
}

// The Undo after a skip: the queue can show the profile again.
export function unskipFeedbackProfile(profileId: string): Promise<void> {
  return request<void>(`/feedback/skip/${profileId}`, { method: "DELETE" });
}

export interface FeedbackReply {
  id: string;
  // null once removed (its author deleted their account).
  text: string | null;
  created_at: string;
  // null once the author's account is deleted.
  author_username: string | null;
  author_is_public: boolean;
  // Whether you wrote it (and so can delete it).
  mine: boolean;
}

// A feedback entry with its thread, as one of its two people sees it.
export interface FeedbackThread {
  entry: FeedbackEntry;
  replies: FeedbackReply[];
  // "owner": it's on your profile. "writer": you wrote it.
  role: "owner" | "writer";
  card: ProfileCardData;
  // Owner only: the profile's private label.
  profile_label: string | null;
  // Writer only: whose profile it is; linked only if the account is public.
  owner_username: string | null;
  owner_is_public: boolean;
  last_activity: string;
  // You have an unread notification about it.
  unread: boolean;
}

// The owner's view: every entry on one of their submitted profiles, with
// its thread, newest activity first.
export function listProfileFeedback(profileId: string): Promise<FeedbackThread[]> {
  return request<FeedbackThread[]>(`/profiles/${profileId}/feedback`);
}

// Feedback on all your profiles, or feedback you've written, newest activity first.
export function listFeedbackThreads(which: "received" | "given"): Promise<FeedbackThread[]> {
  return request<FeedbackThread[]>(`/feedback/${which}`);
}

export function replyToFeedback(feedbackId: string, text: string): Promise<FeedbackThread> {
  return request<FeedbackThread>(`/feedback/${feedbackId}/replies`, jsonBody("POST", { text }));
}

export function deleteReply(replyId: string): Promise<void> {
  return request<void>(`/replies/${replyId}`, { method: "DELETE" });
}

export function editFeedback(feedbackId: string, text: string): Promise<FeedbackEntry> {
  return request<FeedbackEntry>(`/feedback/${feedbackId}`, jsonBody("PATCH", { text }));
}

// Deletes its thread too.
export function deleteFeedback(feedbackId: string): Promise<void> {
  return request<void>(`/feedback/${feedbackId}`, { method: "DELETE" });
}

export function setFeedbackHelpful(feedbackId: string, helpful: boolean): Promise<FeedbackEntry> {
  return request<FeedbackEntry>(`/feedback/${feedbackId}/helpful`, { method: helpful ? "POST" : "DELETE" });
}

// ---- email verification ----

// The link in the verification email; works without logging in.
export function verifyEmail(token: string): Promise<User> {
  return request<User>("/auth/verify-email", jsonBody("POST", { token }));
}

// Emails a new link to the logged-in user (at most one a minute).
export function resendVerificationEmail(): Promise<void> {
  return request<void>("/auth/resend-verification", { method: "POST" });
}

// ---- notifications ----

export interface AppNotification {
  id: string;
  kind: string;
  text: string;
  // Where it leads in the app.
  link: string;
  created_at: string;
  read: boolean;
}

export interface NotificationsState {
  notifications: AppNotification[];
  unread: number;
  // Unread ones about feedback and replies, for the Feedback nav badge.
  unread_feedback: number;
}

export function getNotifications(): Promise<NotificationsState> {
  return request<NotificationsState>("/notifications");
}

export function markNotificationsRead(which: { ids?: string[]; feedback_ids?: string[]; all?: boolean }): Promise<void> {
  return request<void>("/notifications/read", jsonBody("POST", which));
}

// The link in notification emails; works without logging in.
export function unsubscribe(token: string): Promise<{ username: string | null }> {
  return request<{ username: string | null }>("/notifications/unsubscribe", jsonBody("POST", { token }));
}

// ---- reporting ----

export type ReportTargetType = "profile" | "user" | "feedback" | "reply";

// What's wrong, in the reporter's words (1-2000 characters). It changes
// nothing by itself; reporting the same thing again while it's open does
// nothing.
export function sendReport(targetType: ReportTargetType, targetId: string, text: string): Promise<void> {
  return request<void>("/reports", jsonBody("POST", { target_type: targetType, target_id: targetId, text }));
}

// An account you've hidden.
// ---- admins ----

export type ReportAction = "dismiss" | "warn" | "suspend";

export interface AdminReport {
  id: string;
  created_at: string;
  text: string;
  reporter_username: string | null;
  target_type: ReportTargetType;
  target_id: string;
  target_user_id: string;
  target_username: string | null;
  // The reported profile's card (profiles only).
  card: ProfileCardData | null;
  // The reported feedback's or reply's text.
  feedback_text: string | null;
  // Where things stand now.
  target_user_suspended: boolean;
  // Times an admin has warned the account behind it.
  target_user_warnings: number;
  open_reports_on_target: number;
  status: "open" | "actioned" | "dismissed";
  action: ReportAction | null;
  resolved_by_username: string | null;
  resolved_at: string | null;
  // What the admin wrote, which went into the email about it.
  resolution_note: string | null;
}

export function listReports(status: "open" | "resolved"): Promise<AdminReport[]> {
  return request<AdminReport[]>(`/admin/reports?status=${status}`);
}

// message: required to warn or suspend (it goes in the email to the
// account), optional to dismiss (it goes in the email to the reporter).
export function resolveReport(reportId: string, action: ReportAction, message: string): Promise<AdminReport> {
  return request<AdminReport>(`/admin/reports/${reportId}/resolve`, jsonBody("POST", { action, message }));
}

export function liftSuspension(reportId: string): Promise<AdminReport> {
  return request<AdminReport>(`/admin/reports/${reportId}/lift-suspension`, { method: "POST" });
}

// ---- admin dashboard (/admin) ----

export interface NamedCount {
  name: string;
  count: number;
}

// One line of a this-week-against-last-week table.
export interface AdminRow {
  label: string;
  this: number;
  last: number;
}

export interface AdminOverview {
  week_label: string;
  week_start: string;
  internal_included: boolean;
  headline: AdminRow[];
  funnel: AdminRow[];
  referrers: NamedCount[];
  landing_pages: NamedCount[];
  exit_pages: NamedCount[];
  visits: number;
  single_page_visits: number;
  login_visits: number;
  login_visits_completed: number;
  failed_login_visits: number;
  failed_login_visits_recovered: number;
  returning: number;
  previous_signups: number;
  flagged_users: {
    user_id: string;
    username: string | null;
    votes: number;
    visits: number;
    median_response_ms: number | null;
    reasons: string[];
  }[];
  votes_paid_with_karma: number;
  karma_spent: number;
  votes_paid_with_credits: number;
  free_votes: number;
  store_visits: NamedCount[];
  pool: {
    in_pool: number;
    ready: number;
    waiting: number;
    median_days_waiting: number | null;
    waiting_without_votes_this_week: number;
  };
  would_pay: {
    clickers: number;
    opt_ins: number;
    clickers_needed: number;
    opt_ins_needed: number;
    people: {
      user_id: string;
      username: string | null;
      pay_clicks: number;
      opted_in: boolean;
      last_pack: string | null;
      came_from: string | null;
      at_karma_test_limit: boolean;
    }[];
  };
  now: {
    users: number;
    public_users: number;
    suspended_users: number;
    submitted_profiles: number;
    votes: number;
    open_reports: number;
    messages_this_week: number;
    // Emails to the admins that haven't gone out, from the last 30 days.
    unsent: { contact_messages: number; report_alerts: number };
    // Requests that crashed in the last 7 days, most frequent kind first.
    server_errors: {
      total: number;
      groups: { method: string; path: string; error: string; count: number; last_at: string }[];
    };
  };
  trend: { day: string; visitors: number; signups: number; votes: number }[];
  // Feedback, threads, moderation and account choices.
  sections: { title: string; note: string; rows: AdminRow[]; lines: string[] }[];
}

// week: "this", "last" or any date in it (YYYY-MM-DD).
export function getAdminOverview(week: string, includeInternal: boolean): Promise<AdminOverview> {
  const params = new URLSearchParams({ week, include_internal: String(includeInternal) });
  return request<AdminOverview>(`/admin/overview?${params}`);
}

export interface AdminUser {
  id: string;
  username: string | null;
  email: string | null;
  created_at: string;
  is_public: boolean;
  is_admin: boolean;
  suspended: boolean;
  deleted: boolean;
  submitted_profiles: number;
  votes_cast: number;
  karma: number;
  credits: number;
  reports: number;
  open_reports: number;
  warnings: number;
}

export function listAdminUsers(q: string, offset: number): Promise<{ total: number; users: AdminUser[] }> {
  const params = new URLSearchParams({ q, offset: String(offset) });
  return request(`/admin/users?${params}`);
}

export interface AdminMessage {
  id: string;
  created_at: string;
  message: string;
  sender_username: string | null;
  reply_to: string | null;
  page: string | null;
  user_agent: string | null;
}

export function listAdminMessages(): Promise<AdminMessage[]> {
  return request<AdminMessage[]>("/admin/messages");
}

// Guests whose held votes failed the trolling checks
// (docs/design/guest-voting.md), waiting for an admin.
export interface AdminHeldGuest {
  guest_id: string;
  user_id: string | null;
  username: string | null;
  held_votes: number;
  review_since: string;
  reasons: string[];
  median_response_ms: number | null;
  // Of votes with a known order, the share picking the profile shown first.
  shown_first_share: number | null;
}

export function listHeldVotesForReview(): Promise<AdminHeldGuest[]> {
  return request<AdminHeldGuest[]>("/admin/held-votes");
}

// Apply them as they stand now, without the checks, or throw them away.
export function reviewHeldVotes(
  guestId: string,
  action: "apply" | "discard",
): Promise<{ applied: number; dropped: number }> {
  return request(`/admin/held-votes/${guestId}`, jsonBody("POST", { action }));
}
