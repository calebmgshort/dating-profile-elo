// "Tap for more photos" on a card with an album, until the first time
// someone pages through one. Then it's gone from every card, now and on
// later visits.
import { useSyncExternalStore } from "react";

const KEY = "albumHintDone";
const listeners = new Set<() => void>();
// Kept here too, so it still goes away when storage is off.
let done = read();

function read(): boolean {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
}

export function albumHintDone(): boolean {
  return done;
}

export function finishAlbumHint(): void {
  if (done) return;
  done = true;
  try {
    localStorage.setItem(KEY, "1");
  } catch {
    // Comes back next visit.
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Whether to show the hint. */
export function useAlbumHint(): boolean {
  return !useSyncExternalStore(subscribe, albumHintDone);
}
