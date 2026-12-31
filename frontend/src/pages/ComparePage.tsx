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
import FavoriteIcon from "@mui/icons-material/Favorite";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link as RouterLink, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import {
  ABOUT_YOU_MESSAGE,
  ApiError,
  ALL_PAIRS_COMPARED,
  type ComparisonPair,
  type FeedbackEntry,
  GUEST_TOKEN_TAKEN,
  GUEST_VOTE_LIMIT,
  deleteFeedback,
  getMyFeedback,
  getNextComparison,
  submitComparison,
  undoComparison,
} from "../api";
import { dropGuestToken } from "../guest";
import FeedbackDialog from "../components/FeedbackDialog";
import ProfileCard from "../components/ProfileCard";
import PairThumbnail from "../components/PairThumbnail";
import PairViewer from "../components/PairViewer";
import { LETTERS, SIDE_COLORS, pairNames, pickLabel, pickedLine } from "../pairLabels";
import { useUndoable } from "../undo";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; pair: ComparisonPair }
  // On a phone, after a vote: the pair stays up until they ask for the next.
  // picked: null for a tie.
  | { status: "voted"; pair: ComparisonPair; picked: 0 | 1 | null }
  // Nothing left for them to vote on.
  | { status: "finished" }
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

/** The line after a vote: what was picked, with an Undo, or why it
 *  couldn't be undone. */
type LastVote = { line: string } | { error: string };

/** Signing up from the voting page comes back to it. */
const SIGNUP_STATE = { from: "/compare", signup: true };
const LOGIN_STATE = { from: "/compare" };

export default function ComparePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [submitting, setSubmitting] = useState(false);
  const { user, setKarma } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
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
  // What to start the dialog with: the text of feedback just taken back.
  const [feedbackDraft, setFeedbackDraft] = useState("");
  // Feedback just sent from the dialog, which its Undo takes back (deletes)
  // before the owner is emailed, reopening the dialog with its text.
  const [justSent, setJustSent] = useUndoable<FeedbackEntry>();
  // On a phone two full cards don't fit side by side, so both are shown small,
  // and tapping one opens it full screen. From `sm` (600px, a small tablet)
  // up, the two fit as they are.
  const phone = useMediaQuery(useTheme().breakpoints.down("sm"), { noSsr: true });
  // The profile open full screen. It has its own history entry, marked with
  // `key`, so the phone's back button closes it instead of leaving the page.
  const [viewing, setViewing] = useState<{ index: 0 | 1; key: number } | null>(null);
  const viewed = phone && viewing !== null && location.state?.viewing === viewing.key ? viewing.index : null;
  // Gone after a while, or replaced by the next vote's.
  const [lastVote, setLastVote] = useUndoable<LastVote>();

  const showPair = useCallback(
    (pair: ComparisonPair) => {
      if (user) setKarma(pair.voter_karma);
      shownAt.current = performance.now();
      setMyFeedback({});
      setJustSent(null);
      setViewing(null);
      setState({ status: "ready", pair });
      if (!user) return;
      getMyFeedback([pair.profile_a.id, pair.profile_b.id])
        .then((entries) => setMyFeedback(Object.fromEntries(entries.map((e) => [e.profile_id, e]))))
        .catch(() => {});
    },
    // Not `user`: setKarma changes it, so every pair would load another.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [user?.id, setKarma, setJustSent],
  );

  const loadNextPair = useCallback(
    (retried = false) => {
      setState({ status: "loading" });
      getNextComparison(asGuest)
        .then((pair) => showPair(pair))
        .catch((error) => {
          if (error instanceof ApiError && error.status === 409 && error.message === GUEST_TOKEN_TAKEN && !retried) {
            // This browser's held votes are someone else's: start afresh.
            dropGuestToken();
            loadNextPair(true);
          } else if (error instanceof ApiError && error.status === 403 && error.message === GUEST_VOTE_LIMIT) {
            setState({ status: "limit" });
          } else if (error instanceof ApiError && error.status === 404 && error.message === ALL_PAIRS_COMPARED) {
            setState({ status: "finished" });
          } else if (error instanceof ApiError && error.status === 404) {
            setState({ status: "unavailable", message: error.message });
          } else {
            setState({ status: "error", message: "Failed to load profiles to vote on" });
          }
        });
    },
    [asGuest, showPair],
  );

  useEffect(() => {
    loadNextPair();
  }, [loadNextPair]);

  const openViewer = (index: 0 | 1) => {
    const key = Date.now();
    setViewing({ index, key });
    navigate(location, { state: { ...location.state, viewing: key } });
  };
  const closeViewer = () => navigate(-1);

  const signUp = () => navigate("/login", { state: SIGNUP_STATE });

  // picked: null for a tie.
  const vote = async (pair: ComparisonPair, picked: 0 | 1 | null) => {
    const [winner, loser] = picked === 1 ? [pair.profile_b, pair.profile_a] : [pair.profile_a, pair.profile_b];
    setSubmitting(true);
    setLastVote(null);
    try {
      await submitComparison(
        winner.id,
        loser.id,
        {
          draw: picked === null,
          subjectId: pair.subject_id,
          responseMs: Math.round(performance.now() - shownAt.current),
          shownFirstId: pair.profile_a.id,
        },
        asGuest,
      );
      setLastVote({ line: pickedLine(pairNames(pair.profile_a, pair.profile_b), picked, phone) });
      if (phone) setState({ status: "voted", pair, picked });
      else loadNextPair();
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

  const undo = async () => {
    setSubmitting(true);
    try {
      const pair = await undoComparison(asGuest);
      setLastVote(null);
      showPair(pair);
    } catch (error) {
      if (error instanceof ApiError && (error.status === 404 || error.status === 409)) {
        setLastVote({ error: error.status === 404 ? "Too late to undo that one" : error.message });
      } else {
        setLastVote({ error: "Couldn't undo that. Please try again." });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const unsendFeedback = async (entry: FeedbackEntry) => {
    setSubmitting(true);
    try {
      await deleteFeedback(entry.id);
      setJustSent(null);
      setMyFeedback((mine) => {
        const rest = { ...mine };
        delete rest[entry.profile_id];
        return rest;
      });
      setFeedbackDraft(entry.text ?? "");
      setFeedbackFor(entry.profile_id);
    } catch {
      // Still sent; it can be edited or deleted from the Feedback page.
      setJustSent(null);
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

  if (state.status === "finished") {
    return (
      <Paper variant="outlined" sx={{ p: 3, maxWidth: 560, mx: "auto", textAlign: "center" }}>
        <Typography variant="h5" component="h1" gutterBottom>
          You've voted on every pair
        </Typography>
        <Typography color="text.secondary" sx={{ mb: 2 }}>
          {user
            ? "Thanks for helping. Want to know how your own profile does?"
            : "Thanks for helping. Sign up to make your votes count and find out how your own profile does."}
        </Typography>
        <Button
          variant="contained"
          size="large"
          data-track="finished_get_votes"
          onClick={() => (user ? navigate("/") : navigate("/login", { state: { from: "/", signup: true } }))}
        >
          Get votes on my profile
        </Button>
      </Paper>
    );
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
  const picked = state.status === "voted" ? state.picked : undefined;
  const voted = picked !== undefined;
  // The pair came with the count from before this vote.
  const held = pair.held_votes === null ? null : pair.held_votes + (voted ? 1 : 0);
  const showNudge = !user && !nudgeHidden && held !== null && held >= NUDGE_AFTER;
  const names = pairNames(profile_a, profile_b);
  const undoable = lastVote !== null && "line" in lastVote;

  const feedbackLink = (index: 0 | 1) => {
    const profile = index === 0 ? profile_a : profile_b;
    const side = index === 0 ? "first" : "second";
    const sentHere = justSent?.profile_id === profile.id ? justSent : null;
    return sentHere ? (
      <Typography variant="body2" color="text.secondary" aria-live="polite">
        Feedback sent{" · "}
        <Link
          component="button"
          type="button"
          variant="body2"
          underline="hover"
          disabled={submitting}
          data-track="compare_feedback_undo"
          data-track-side={side}
          onClick={() => unsendFeedback(sentHere)}
          sx={{ fontWeight: 500, verticalAlign: "baseline" }}
        >
          Undo
        </Link>
      </Typography>
    ) : (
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
  };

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
    <Stack spacing={phone ? 2 : 3} sx={phone ? { mt: -2 } : undefined}>
      <Box textAlign="center">
        <Typography variant="h4" aria-live="polite" sx={{ typography: { xs: "h5", md: "h4" } }}>
          {voted ? pickedLine(names, picked, true) : "Which do you prefer?"}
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
        {/* Right after a vote on a phone, the heading and the Undo button say it. */}
        {lastVote && !(voted && undoable) && (
          <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }} aria-live="polite" data-testid="last-vote">
            {"error" in lastVote ? (
              lastVote.error
            ) : (
              <>
                {lastVote.line}
                {" · "}
                <Link
                  component="button"
                  type="button"
                  variant="body2"
                  underline="hover"
                  disabled={submitting}
                  data-track="vote_undo"
                  onClick={undo}
                  sx={{ fontWeight: 500, verticalAlign: "baseline" }}
                >
                  Undo
                </Link>
              </>
            )}
          </Typography>
        )}
      </Box>
      {!phone && nudge}
      {phone ? (
        <>
          <Box sx={{ position: "relative", display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 1.25, opacity: submitting ? 0.6 : 1 }}>
            {([profile_a, profile_b] as const).map((profile, i) => (
              <PairThumbnail
                key={profile.id}
                profile={profile}
                index={i as 0 | 1}
                result={!voted ? null : picked === null ? "tied" : picked === i ? "picked" : "passed"}
                disabled={submitting}
                onOpen={() => openViewer(i as 0 | 1)}
              />
            ))}
            {(!voted || picked === null) && (
              <Box
                aria-hidden
                sx={{
                  position: "absolute",
                  // Halfway down the photos, which are 3:4 and half the width.
                  top: "calc((100vw - 42px) / 3)",
                  left: "50%",
                  transform: "translate(-50%, -50%)",
                  width: 38,
                  height: 38,
                  borderRadius: "50%",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  bgcolor: "background.paper",
                  boxShadow: 2,
                  typography: "body2",
                  fontWeight: 700,
                  pointerEvents: "none",
                }}
              >
                {voted ? "=" : "or"}
              </Box>
            )}
          </Box>
          {/* Stays in reach on a screen too short for the whole page. */}
          <Box sx={{ position: "sticky", bottom: 0, zIndex: 1, py: 1, bgcolor: "background.default", display: "flex", flexWrap: "wrap", gap: 1.25 }}>
            {voted ? (
              <>
                {undoable && (
                  <Button
                    variant="outlined"
                    disabled={submitting}
                    data-track="vote_undo"
                    onClick={undo}
                    sx={{ height: 52, px: 3, bgcolor: "background.paper" }}
                  >
                    Undo
                  </Button>
                )}
                <Button
                  variant="contained"
                  disabled={submitting}
                  data-track="compare_next"
                  onClick={() => loadNextPair()}
                  sx={{ height: 52, flex: 1, fontSize: "1.05rem" }}
                >
                  Next pair
                </Button>
              </>
            ) : (
              <>
                {([0, 1] as const).map((index) => (
                  <Button
                    key={index}
                    variant="contained"
                    color={SIDE_COLORS[index]}
                    disabled={submitting}
                    data-track="vote_pick"
                    data-track-side={index === 0 ? "first" : "second"}
                    data-track-via="both"
                    onClick={() => vote(pair, index)}
                    sx={{ height: 52, flex: 1, fontSize: "1.05rem" }}
                  >
                    Vote {LETTERS[index]}
                  </Button>
                ))}
                <Button
                  variant="outlined"
                  fullWidth
                  disabled={submitting}
                  data-track="vote_tie"
                  onClick={() => vote(pair, null)}
                  sx={{ height: 44, bgcolor: "background.paper" }}
                >
                  It's a tie
                </Button>
              </>
            )}
          </Box>
          {nudge}
          <PairViewer
            profiles={[profile_a, profile_b]}
            shown={voted ? null : viewed}
            disabled={submitting}
            reportable={!!user}
            onShow={(index) => setViewing((now) => now && { ...now, index })}
            onClose={closeViewer}
            onVote={(index) => {
              closeViewer();
              vote(pair, index);
            }}
            onReported={() => {
              closeViewer();
              loadNextPair();
            }}
            footer={feedbackLink}
          />
        </>
      ) : (
        <>
          <Box sx={{ display: "flex", gap: 4, justifyContent: "center", alignItems: "flex-start" }}>
            {([profile_a, profile_b] as const).map((profile, i) => {
              const index = i as 0 | 1;
              return (
                <Stack key={profile.id} spacing={2} alignItems="center" sx={{ width: "100%", maxWidth: 380, opacity: submitting ? 0.6 : 1 }}>
                  <ProfileCard profile={profile} reportable={!!user} onReported={() => loadNextPair()} />
                  <Button
                    variant="contained"
                    color="secondary"
                    size="large"
                    fullWidth
                    disabled={submitting}
                    startIcon={<FavoriteIcon />}
                    data-track="vote_pick"
                    data-track-side={index === 0 ? "first" : "second"}
                    onClick={() => vote(pair, index)}
                  >
                    {pickLabel(names, index)}
                  </Button>
                  {feedbackLink(index)}
                </Stack>
              );
            })}
          </Box>
          <Box display="flex" justifyContent="center">
            <Button disabled={submitting} data-track="vote_tie" onClick={() => vote(pair, null)}>
              Tie / can't decide
            </Button>
          </Box>
        </>
      )}
      <FeedbackDialog
        profileId={feedbackFor}
        existing={feedbackFor ? (myFeedback[feedbackFor] ?? null) : null}
        draft={feedbackDraft}
        onClose={(saved) => {
          // Back to the same pair.
          if (saved) {
            // New feedback (not an edit) can be taken back for a while.
            if (!myFeedback[saved.profile_id]) setJustSent(saved);
            setMyFeedback((mine) => ({ ...mine, [saved.profile_id]: saved }));
          }
          setFeedbackDraft("");
          setFeedbackFor(null);
        }}
      />
    </Stack>
  );
}
