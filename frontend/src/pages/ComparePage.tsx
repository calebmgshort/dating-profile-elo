import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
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
import FlipBar from "../components/FlipBar";
import ProfileCard from "../components/ProfileCard";
import { type Place, placeToKeep } from "../flip";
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

/** The parts of a card and where each sits on screen, in page order. */
function cardSections(card: HTMLElement): Place[] {
  return [...card.querySelectorAll<HTMLElement>("[data-card-section]")].map((el) => ({
    section: el.dataset.cardSection!,
    top: el.getBoundingClientRect().top,
  }));
}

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
  // the voter flips between them. Both stay mounted, so each keeps its place
  // in its album.
  const oneAtATime = useMediaQuery(useTheme().breakpoints.down("md"), { noSsr: true });
  const [shown, setShown] = useState<0 | 1>(0);
  const [flipped, setFlipped] = useState(false);
  const cards = useRef<(HTMLElement | null)[]>([]);
  const keepPlace = useRef<Place | null>(null);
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

  const flip = () => {
    const card = cards.current[shown];
    // From the top of the page, a flip stays there.
    keepPlace.current = card && window.scrollY > 0 ? placeToKeep(cardSections(card)) : null;
    setShown(shown === 0 ? 1 : 0);
    setFlipped(true);
  };

  // The cards differ in length, so after a flip put the part being read back
  // where it was on screen.
  useLayoutEffect(() => {
    const place = keepPlace.current;
    const card = cards.current[shown];
    keepPlace.current = null;
    if (!place || !card) return;
    const now = cardSections(card).find((s) => s.section === place.section);
    if (now) window.scrollBy({ top: now.top - place.top, behavior: "instant" });
  }, [shown]);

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
      {showNudge && (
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
      )}
      {/* One at a time, both cards share a grid cell and one is hidden. The
          cell is as tall as the longer card, so a flip never runs out of page
          to scroll. */}
      <Box
        sx={
          oneAtATime
            ? { display: "grid", gridTemplateColumns: "minmax(0, 1fr)", justifyItems: "center", alignItems: "start" }
            : { display: "flex", gap: 4, justifyContent: "center", alignItems: "flex-start" }
        }
      >
        {[profile_a, profile_b].map((profile, index) => {
          const other = index === 0 ? profile_b : profile_a;
          return (
            <Stack
              key={profile.id}
              ref={(el: HTMLElement | null) => {
                cards.current[index] = el;
              }}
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
              {!oneAtATime && (
                <Button
                  variant="contained"
                  size="large"
                  fullWidth
                  disabled={submitting}
                  data-track="vote_pick"
                  data-track-side={index === 0 ? "first" : "second"}
                  onClick={() => handlePick(pair, profile.id, other.id)}
                >
                  Pick this profile
                </Button>
              )}
              <Link
                component="button"
                type="button"
                variant="body2"
                underline="hover"
                color="text.secondary"
                disabled={submitting}
                data-track="compare_feedback_open"
                data-track-side={index === 0 ? "first" : "second"}
                onClick={() => (user ? setFeedbackFor(profile.id) : signUp())}
              >
                {!user ? "Sign up to give feedback" : myFeedback[profile.id] ? "Edit your feedback" : "Give feedback"}
              </Link>
            </Stack>
          );
        })}
      </Box>
      <Box display="flex" justifyContent="center">
        <Button
          disabled={submitting || !canVote}
          data-track="vote_tie"
          onClick={() => handlePick(pair, profile_a.id, profile_b.id, true)}
        >
          Tie / can't decide
        </Button>
      </Box>
      {oneAtATime && (
        <FlipBar
          shown={shown === 0 ? profile_a : profile_b}
          other={shown === 0 ? profile_b : profile_a}
          side={shown === 0 ? "first" : "second"}
          seenBoth={flipped}
          submitting={submitting}
          onFlip={flip}
          onPick={() =>
            shown === 0
              ? handlePick(pair, profile_a.id, profile_b.id)
              : handlePick(pair, profile_b.id, profile_a.id)
          }
        />
      )}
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
