// Voting before your votes can count (docs/design/guest-voting.md): a random
// token this browser makes up the first time someone votes without an
// account that can vote yet. The server holds those votes under it, and
// counts them once the account is ready.
//
// Not an analytics id (see visit.ts): it only exists because the person
// chose to vote, so it's kept whatever the analytics choice is. The Privacy
// page says so.

const STORAGE_KEY = "guestVoterToken";

// localStorage can be unavailable (some private modes); then the token
// lasts as long as the page.
let fallbackToken: string | null = null;

function read(): string | null {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return fallbackToken;
  }
}

/** The token, making one if there's none yet. */
export function guestToken(): string {
  const existing = read();
  if (existing) return existing;
  const token = crypto.randomUUID().replace(/-/g, "");
  try {
    localStorage.setItem(STORAGE_KEY, token);
  } catch {
    fallbackToken = token;
  }
  return token;
}

/** The token if this browser has one, without making one. */
export function existingGuestToken(): string | null {
  return read();
}

/** Forget the token: its votes have counted, or they belong to another
 *  account. */
export function dropGuestToken(): void {
  fallbackToken = null;
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nothing stored.
  }
}
