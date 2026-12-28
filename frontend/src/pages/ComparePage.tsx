import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import CheckIcon from "@mui/icons-material/Check";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import {
  ABOUT_YOU_MESSAGE,
  ApiError,
  type ComparisonPair,
  type FeedbackEntry,
  GUEST_TOKEN_TAKEN,
  GUEST_VOTE_LIMIT,
  getMyFeedback,
  getNextComparison,
  submitComparison,
} from "../api";
import { dropGuestToken } from "../guest";
import FeedbackDialog from "../components/FeedbackDialog";
import ProfileCard from "../components/ProfileCard";
import { pairNames, pickLabel, tabLabel } from "../flip";
import { useKarmaRules } from "../karmaRules";
import { storeLink } from "../store";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; pair: ComparisonPair }
  | { status: "unavailable"; message: string }
  // A guest at the most votes they can hold: time to sign up.
  | { status: "limit" }
  | { status: "error"; message: string };

// Held votes after which a guest is shown, once, what signing up gets them.
const NUDGE_AFTER = 10;
const NUDGE_DISMISSED_KEY = "guestNudgeDismissed";

function nudgeDismissed(): boolean {
  try {
    return localStorage.getItem(NUDGE_DISMISSED_KEY) === "1";
  } catch {
    return false;
  }
}

/** Signing up from the voting page comes back to it. */
const SIGNUP_STATE = { from: "/compare", signup: true };
const LOGIN_STATE = { from: "/compare" };

export default function ComparePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const rules = useKarmaRules();
  const [submitting, setSubmitting] = useState(false);
  const { user, setKarma } = useAuth();
  const navigate = useNavigate();
  // Votes are held until the account can vote (docs/design/guest-voting.md):
  // with no account, or before the email is confirmed.
  const asGuest = !user || !user.email_verified;
  const [nudgeHidden, setNudgeHidden] = useState(nudgeDismissed);
  // When the current pair appeared, for the vote's response time.
  const shownAt = useRef(0);
  // Your own feedback on the pair's profiles, by profile id, for the
  // "Give feedback" / "Edit your feedback" links.
  const [myFeedback, setMyFeedback] = useState<Record<string, FeedbackEntry>>({});
  // The profile the feedback dialog is open for. Time spent writing counts
  // toward the vote's response time: it's time spent looking at the pair.
  const [feedbackFor, setFeedbackFor] = useState<string | null>(null);
  // On a phone two cards don't fit side by side, so one shows at a time and
  // a toggle above switches between them. Both stay mounted, so each keeps
  // its place in its album. Voting waits until both have been seen. From
  // `sm` (600px, a small tablet) up, the two fit side by side.
  const oneAtATime = useMediaQuery(useTheme().breakpoints.down("sm"), { noSsr: true });
  const [shown, setShown] = useState<0 | 1>(0);
  const [flipped, setFlipped] = useState(false);
  const toggle = useRef<HTMLDivElement | null>(null);
  const canVote = !oneAtATime || flipped;

  const loadNextPair = useCallback(
    (retried = false) => {
      setState({ status: "loading" });
      getNextComparison(asGuest)
        .then((pair) => {
          if (user) setKarma(pair.voter_karma);
          shownAt.current = performance.now();
          setMyFeedback({});
          setShown(0);
          setFlipped(false);
          setState({ status: "ready", pair });
          if (!user) return;
          getMyFeedback([pair.profile_a.id, pair.profile_b.id])
            .then((entries) => setMyFeedback(Object.fromEntries(entries.map((e) => [e.profile_id, e]))))
            .catch(() => {});
        })
        .catch((error) => {
          if (error instanceof ApiError && error.status === 409 && error.message === GUEST_TOKEN_TAKEN && !retried) {
            // This browser's held votes are someone else's: start afresh.
            dropGuestToken();
            loadNextPair(true);
          } else if (error instanceof ApiError && error.status === 403 && error.message === GUEST_VOTE_LIMIT) {
            setState({ status: "limit" });
          } else if (error instanceof ApiError && error.status === 404) {
            setState({ status: "unavailable", message: error.message });
          } else {
            setState({ status: "error", message: "Failed to load profiles to vote on" });
          }
        });
    },
    // Not `user`: setKarma changes it, so every pair would load another.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [asGuest, user?.id, setKarma],
  );

  useEffect(() => {
    loadNextPair();
  }, [loadNextPair]);

  const show = (index: 0 | 1) => {
    if (index === shown) return;
    setShown(index);
    setFlipped(true);
    // Switched from the button under the card: start the other one from its
    // top, toggle included.
    const top = toggle.current?.getBoundingClientRect().top;
    if (top !== undefined && top < 0) toggle.current?.scrollIntoView({ block: "start" });
  };

  const signUp = () => navigate("/login", { state: SIGNUP_STATE });

  const handlePick = async (pair: ComparisonPair, winnerId: string, loserId: string, draw = false) => {
    setSubmitting(true);
    try {
      await submitComparison(
        winnerId,
        loserId,
        {
          draw,
          subjectId: pair.subject_id,
          responseMs: Math.round(performance.now() - shownAt.current),
          shownFirstId: pair.profile_a.id,
        },
        asGuest,
      );
      loadNextPair();
    } catch (error) {
      if (error instanceof ApiError && error.status === 403 && error.message === GUEST_VOTE_LIMIT) {
        setState({ status: "limit" });
      } else if (error instanceof ApiError && error.status === 409 && error.message !== ABOUT_YOU_MESSAGE) {
        // Already voted on (say, in another tab), a profile has since been
        // deleted, or the held votes are someone else's, which loading the
        // next pair sorts out.
        loadNextPair();
      } else {
        setState({ status: "error", message: "Failed to submit your pick" });
      }
    } finally {
      setSubmitting(false);
    }
  };

  if (state.status === "loading") {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }

  if (state.status === "unavailable") {
    return <Alert severity="info">{state.message}</Alert>;
  }

  if (state.status === "limit") {
    return (
      <Paper variant="outlined" sx={{ p: 3, maxWidth: 560, mx: "auto", textAlign: "center" }}>
        <Typography variant="h6" gutterBottom>
          {user ? "Confirm your email to keep voting" : "Sign up to keep voting"}
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 2 }}>
          {user
            ? `Open the link we sent to ${user.email}. Your votes will count, and you can keep voting.`
            : "You've voted as much as you can without an account. Sign up and your votes will count, along with the karma they earned. Votes are kept for 30 days."}
        </Typography>
        {!user && (
          <Button variant="contained" data-track="guest_limit_signup" onClick={signUp}>
            Sign up
          </Button>
        )}
      </Paper>
    );
  }

  if (state.status === "error") {
    return <Alert severity="error">{state.message}</Alert>;
  }

  const { pair } = state;
  const { profile_a, profile_b } = pair;
  const held = pair.held_votes;
  const showNudge = !user && !nudgeHidden && held !== null && held >= NUDGE_AFTER;
  const names = pairNames(profile_a, profile_b);
  const pick = (index: 0 | 1) =>
    index === 0 ? handlePick(pair, profile_a.id, profile_b.id) : handlePick(pair, profile_b.id, profile_a.id);
  const tie = () => handlePick(pair, profile_a.id, profile_b.id, true);

  const nudge = showNudge && (
    <Paper variant="outlined" sx={{ p: 2, maxWidth: 640, mx: "auto" }}>
      <Typography sx={{ mb: 1 }}>
        Your {held} votes and {held} karma are waiting. Sign up to make them count and get your own profile
        rated. Votes are kept for 30 days.
      </Typography>
      <Stack direction="row" spacing={1}>
        <Button variant="contained" size="small" data-track="guest_nudge_signup" onClick={signUp}>
          Sign up
        </Button>
        <Button
          size="small"
          color="inherit"
          data-track="guest_nudge_dismiss"
          onClick={() => {
            try {
              localStorage.setItem(NUDGE_DISMISSED_KEY, "1");
            } catch {
              // Comes back next visit.
            }
            setNudgeHidden(true);
          }}
        >
          Not now
        </Button>
      </Stack>
    </Paper>
  );

  return (
    <Stack spacing={3}>
      <Box textAlign="center">
        <Typography variant="h4" sx={{ typography: { xs: "h5", md: "h4" } }}>
          Which profile do you prefer?
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Tap the left or right side of a photo to move through the album. Each vote earns you
          karma, which you can allocate to your own profiles to get them votes.
          {rules?.checkout_open && user && (
            <>
              {" "}
              You can also{" "}
              <Link component={RouterLink} to={storeLink("compare")} data-track="compare_store_link">
                get credits
              </Link>
              .
            </>
          )}
        </Typography>
        {held !== null && (
          <Typography variant="body2" sx={{ mt: 1, fontWeight: 500 }} data-testid="held-votes-line">
            {pair.held_for_review ? (
              "Some of your votes are being checked before they count"
            ) : (
              <>
                <Tooltip title="Votes are kept for 30 days.">
                  <span>
                    {held} {held === 1 ? "vote" : "votes"}
                  </span>
                </Tooltip>
                {" · "}
                {user ? (
                  "confirm your email and they'll count"
                ) : (
                  <>
                    they'll count once you{" "}
                    <Link component={RouterLink} to="/login" state={SIGNUP_STATE} data-track="held_line_signup">
                      sign up
                    </Link>{" "}
                    or{" "}
                    <Link component={RouterLink} to="/login" state={LOGIN_STATE} data-track="held_line_login">
                      log in
                    </Link>
                  </>
                )}
              </>
            )}
          </Typography>
        )}
      </Box>
      {!oneAtATime && nudge}
      {oneAtATime && (
        <ToggleButtonGroup
          ref={toggle}
          exclusive
          fullWidth
          size="small"
          color="primary"
          aria-label="Profile showing"
          value={shown}
          onChange={(_, index: 0 | 1 | null) => index !== null && show(index)}
          // Not mx: "auto": the page's Stack resets its children's margins.
          sx={{ maxWidth: 380, width: "100%", alignSelf: "center" }}
        >
          {([0, 1] as const).map((index) => (
            <ToggleButton
              key={index}
              value={index}
              data-track="compare_flip"
              sx={{ minWidth: 0, gap: 0.5, textTransform: "none" }}
            >
              <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {tabLabel(names, index)}
              </Box>
              {(index === 0 || flipped) && <CheckIcon fontSize="small" aria-label="seen" />}
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      )}
      {/* One at a time, both cards share a grid cell and one is hidden. The
          cell is as tall as the longer card, so switching never runs out of
          page to scroll. */}
      <Box
        sx={
          oneAtATime
            ? { display: "grid", gridTemplateColumns: "minmax(0, 1fr)", justifyItems: "center", alignItems: "start" }
            : { display: "flex", gap: 4, justifyContent: "center", alignItems: "flex-start" }
        }
      >
        {([profile_a, profile_b] as const).map((profile, i) => {
          const index = i as 0 | 1;
          const side = index === 0 ? "first" : "second";
          const feedbackLink = (
            <Link
              component="button"
              type="button"
              variant="body2"
              underline="hover"
              color="text.secondary"
              disabled={submitting}
              data-track="compare_feedback_open"
              data-track-side={side}
              onClick={() => (user ? setFeedbackFor(profile.id) : signUp())}
            >
              {!user ? "Sign up to give feedback" : myFeedback[profile.id] ? "Edit your feedback" : "Give feedback"}
            </Link>
          );
          return (
            <Stack
              key={profile.id}
              spacing={2}
              alignItems="center"
              sx={{
                width: "100%",
                maxWidth: 380,
                opacity: submitting ? 0.6 : 1,
                ...(oneAtATime && { gridArea: "1 / 1", visibility: index === shown ? "visible" : "hidden" }),
              }}
            >
              <ProfileCard profile={profile} reportable={!!user} onReported={() => loadNextPair()} />
              {oneAtATime ? (
                <>
                  {/* Until both are seen, this button takes you to the other. */}
                  <Button
                    variant={flipped ? "contained" : "outlined"}
                    size="large"
                    fullWidth
                    disabled={submitting}
                    data-track={flipped ? "vote_pick" : "compare_flip"}
                    data-track-side={side}
                    onClick={() => (flipped ? pick(index) : show(index === 0 ? 1 : 0))}
                    sx={{ textTransform: "none" }}
                  >
                    {pickLabel(names, index, flipped)}
                  </Button>
                  <Stack direction="row" spacing={3} justifyContent="center">
                    <Link
                      component="button"
                      type="button"
                      variant="body2"
                      underline="hover"
                      color="text.secondary"
                      disabled={submitting || !canVote}
                      data-track="vote_tie"
                      onClick={tie}
                      sx={{ "&:disabled": { opacity: 0.5, cursor: "default", textDecoration: "none" } }}
                    >
                      Tie / can't decide
                    </Link>
                    {feedbackLink}
                  </Stack>
                </>
              ) : (
                <>
                  <Button
                    variant="contained"
                    size="large"
                    fullWidth
                    disabled={submitting}
                    data-track="vote_pick"
                    data-track-side={side}
                    onClick={() => pick(index)}
                  >
                    Pick this profile
                  </Button>
                  {feedbackLink}
                </>
              )}
            </Stack>
          );
        })}
      </Box>
      {!oneAtATime && (
        <Box display="flex" justifyContent="center">
          <Button disabled={submitting} data-track="vote_tie" onClick={tie}>
            Tie / can't decide
          </Button>
        </Box>
      )}
      {oneAtATime && nudge}
      <FeedbackDialog
        profileId={feedbackFor}
        existing={feedbackFor ? (myFeedback[feedbackFor] ?? null) : null}
        onClose={(saved) => {
          // Back to the same pair.
          if (saved) setMyFeedback((mine) => ({ ...mine, [saved.profile_id]: saved }));
          setFeedbackFor(null);
        }}
      />
    </Stack>
  );
}
