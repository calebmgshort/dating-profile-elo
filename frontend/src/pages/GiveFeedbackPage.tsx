import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import {
  ApiError,
  FEEDBACK_MAX_LENGTH,
  FEEDBACK_RULE,
  type FeedbackQueueItem,
  getNextFeedbackProfile,
  giveFeedback,
  skipFeedbackProfile,
} from "../api";
import ProfileCard from "../components/ProfileCard";

const PLACEHOLDER =
  "Which photo works best, and which would you drop? What would you change in the bio? What's your first impression?";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; item: FeedbackQueueItem }
  | { status: "empty" }
  | { status: "error"; message: string };

/** /give-feedback: one profile at a time, with the feedback form beside it
 *  (below on phones). Which profile comes next is the server's
 *  (docs/design/feedback-reputation.md). */
export default function GiveFeedbackPage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sentCount, setSentCount] = useState(0);

  const loadNext = useCallback(() => {
    setState({ status: "loading" });
    setText("");
    setError(null);
    getNextFeedbackProfile()
      .then((item) => setState({ status: "ready", item }))
      .catch((err) => {
        if (err instanceof ApiError && err.status === 404) setState({ status: "empty" });
        else setState({ status: "error", message: "Couldn't load a profile" });
      });
  }, []);

  useEffect(() => {
    loadNext();
  }, [loadNext]);

  if (state.status === "loading") {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }
  if (state.status === "error") return <Alert severity="error">{state.message}</Alert>;
  if (state.status === "empty") {
    return (
      <Box sx={{ maxWidth: 560, mx: "auto", textAlign: "center", py: 4 }}>
        <Typography variant="h5" gutterBottom>
          You've given feedback on every profile there is. Thank you!
        </Typography>
        <Typography color="text.secondary" gutterBottom>
          New profiles will show up here.
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mt: 3 }}>
          {FEEDBACK_RULE}
        </Typography>
      </Box>
    );
  }

  const { card, owner_username } = state.item;

  const act = async (fn: () => Promise<unknown>, after?: () => void) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      after?.();
      loadNext();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const send = (event: FormEvent) => {
    event.preventDefault();
    act(() => giveFeedback(card.id, text), () => setSentCount((n) => n + 1));
  };

  return (
    <Stack spacing={3}>
      <Box textAlign="center">
        <Typography variant="h4">Give feedback</Typography>
        <Typography variant="body2" color="text.secondary">
          Only the profile's owner will read what you write. {FEEDBACK_RULE}
        </Typography>
      </Box>
      <Stack
        direction={{ xs: "column", md: "row" }}
        spacing={4}
        justifyContent="center"
        alignItems={{ xs: "center", md: "flex-start" }}
      >
        <Box sx={{ width: "100%", maxWidth: 380 }}>
          <ProfileCard profile={card} reportable onReported={loadNext} />
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1, textAlign: "center" }}>
            {owner_username ? (
              <>
                By{" "}
                <Link component={RouterLink} to={`/u/${owner_username}`}>
                  {owner_username}
                </Link>
              </>
            ) : (
              "By someone with a private account"
            )}
          </Typography>
        </Box>
        <Box component="form" onSubmit={send} sx={{ width: "100%", maxWidth: 480 }}>
          {error && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {error}
            </Alert>
          )}
          <TextField
            label="Your feedback"
            placeholder={PLACEHOLDER}
            InputLabelProps={{ shrink: true }}
            multiline
            minRows={8}
            fullWidth
            value={text}
            onChange={(e) => setText(e.target.value)}
            inputProps={{ maxLength: FEEDBACK_MAX_LENGTH }}
            helperText={`${text.length}/${FEEDBACK_MAX_LENGTH}`}
          />
          <Stack direction="row" spacing={2} sx={{ mt: 2 }}>
            <Button
              type="submit"
              variant="contained"
              size="large"
              disabled={busy || !text.trim()}
              data-track="feedback_send"
            >
              Send
            </Button>
            <Button
              size="large"
              disabled={busy}
              data-track="feedback_skip"
              onClick={() => act(() => skipFeedbackProfile(card.id))}
            >
              Skip
            </Button>
          </Stack>
          {sentCount > 0 && (
            <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
              Sent {sentCount} this visit. Thanks!
            </Typography>
          )}
        </Box>
      </Stack>
    </Stack>
  );
}
