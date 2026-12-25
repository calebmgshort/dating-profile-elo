import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";

import { type AdminHeldGuest, ApiError, listHeldVotesForReview, reviewHeldVotes } from "../api";

/** The Admin page's Held votes tab (/admin/held-votes): votes cast before an
 *  account could vote that failed the trolling checks
 *  (docs/design/guest-voting.md). They count for nothing until applied here. */
export default function AdminHeldVotesPage() {
  const [guests, setGuests] = useState<AdminHeldGuest[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const load = useCallback(() => {
    listHeldVotesForReview()
      .then(setGuests)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load held votes"));
  }, []);

  useEffect(load, [load]);

  const review = async (guest: AdminHeldGuest, action: "apply" | "discard") => {
    setBusy(guest.guest_id);
    setDone(null);
    try {
      const result = await reviewHeldVotes(guest.guest_id, action);
      setDone(
        action === "apply"
          ? `Applied ${result.applied} votes${result.dropped ? `, dropped ${result.dropped} that can't count` : ""}.`
          : `Discarded ${result.dropped} votes.`,
      );
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't do that");
    } finally {
      setBusy(null);
    }
  };

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!guests)
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );

  return (
    <Stack spacing={2} sx={{ maxWidth: 900 }}>
      {done && <Alert severity="success">{done}</Alert>}
      <Typography variant="body2" color="text.secondary">
        Votes cast before an account could vote, which looked like careless or automated voting. Nothing here
        counts until you apply it. Applying counts them as of now; discarding deletes them, with no karma for them.
        An unusual taste isn't trolling on its own.
      </Typography>
      {guests.length === 0 && <Typography color="text.secondary">Nothing waiting for review.</Typography>}
      {guests.map((guest) => (
        <Paper key={guest.guest_id} sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography variant="subtitle1">
            {guest.username ?? "No account"} · {guest.held_votes} votes
          </Typography>
          <Typography variant="body2" color="text.secondary" gutterBottom>
            Flagged {new Date(guest.review_since).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
            {guest.median_response_ms !== null && ` · ${(guest.median_response_ms / 1000).toFixed(1)}s per vote at the median`}
            {guest.shown_first_share !== null &&
              ` · picked the profile shown first ${Math.round(guest.shown_first_share * 100)}% of the time`}
          </Typography>
          <Box component="ul" sx={{ mt: 0, pl: 3 }}>
            {guest.reasons.map((reason) => (
              <li key={reason}>
                <Typography variant="body2">{reason}</Typography>
              </li>
            ))}
          </Box>
          <Stack direction="row" spacing={1}>
            <Button
              variant="contained"
              size="small"
              disabled={busy !== null || guest.user_id === null}
              onClick={() => review(guest, "apply")}
            >
              Apply
            </Button>
            <Button
              variant="outlined"
              color="error"
              size="small"
              disabled={busy !== null}
              onClick={() => review(guest, "discard")}
            >
              Discard
            </Button>
          </Stack>
        </Paper>
      ))}
    </Stack>
  );
}
