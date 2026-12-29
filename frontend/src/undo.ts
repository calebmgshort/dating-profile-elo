import { useEffect, useState } from "react";

// How long an Undo stays after a vote, a skip or sending feedback. The
// server allows a little longer (app.voting.UNDO_WINDOW for votes, and
// app.notifications.FEEDBACK_EMAIL_DELAY before feedback is emailed), so a
// late tap still works.
export const UNDO_SHOWN_MS = 60_000;

/** A value that clears itself UNDO_SHOWN_MS after it was last set: what an
 *  Undo would take back. */
export function useUndoable<T>(): [T | null, (value: T | null) => void] {
  const [value, setValue] = useState<T | null>(null);
  useEffect(() => {
    if (value === null) return;
    const timer = window.setTimeout(() => setValue(null), UNDO_SHOWN_MS);
    return () => window.clearTimeout(timer);
  }, [value]);
  return [value, setValue];
}
