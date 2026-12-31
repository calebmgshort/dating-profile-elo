import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import ButtonBase from "@mui/material/ButtonBase";
import CircularProgress from "@mui/material/CircularProgress";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import CheckIcon from "@mui/icons-material/Check";
import DragHandleIcon from "@mui/icons-material/DragHandle";
import FavoriteIcon from "@mui/icons-material/Favorite";
import SwapHorizIcon from "@mui/icons-material/SwapHoriz";
import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import {
  ABOUT_YOU_MESSAGE,
  ApiError,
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
import { track } from "../analytics";
import { dropGuestToken } from "../guest";
import AuthImage from "../components/AuthImage";
import FeedbackDialog from "../components/FeedbackDialog";
import ProfileCard from "../components/ProfileCard";
import SwipeCard, { type SwipeCardHandle } from "../components/SwipeCard";
import { pairNames, pickLabel, pickedLine, seeOtherFirst, swipeHint, tabLabel } from "../flip";
import { useUndoable } from "../undo";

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

/** The line after a vote: what was picked, with an Undo, or why it
 *  couldn't be undone. */
type LastVote = { line: string } | { error: string };

/** The heart's color, and the look of the round buttons under a card. */
const HEART = "#ff4f81";
const ROUND = { border: 1, borderColor: "divider", bgcolor: "background.paper", boxShadow: 2 } as const;

/** Signing up from the voting page comes back to it. */
const SIGNUP_STATE = { from: "/compare", signup: true };
const LOGIN_STATE = { from: "/compare" };

export default function ComparePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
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
  // What to start the dialog with: the text of feedback just taken back.
  const [feedbackDraft, setFeedbackDraft] = useState("");
  // Feedback just sent from the dialog, which its Undo takes back (deletes)
  // before the owner is emailed, reopening the dialog with its text.
  const [justSent, setJustSent] = useUndoable<FeedbackEntry>();
  // On a phone two cards don't fit side by side, so they're a deck of two:
  // swipe left (or the swap button) brings the other forward, swipe right
  // (or the heart) picks the one showing, once both have been seen. Both
  // stay mounted, so each keeps its place in its album. From `sm` (600px, a
  // small tablet) up, the two fit side by side.
  const oneAtATime = useMediaQuery(useTheme().breakpoints.down("sm"), { noSsr: true });
  const [shown, setShown] = useState<0 | 1>(0);
  const [flipped, setFlipped] = useState(false);
  // While a card is dragged or flying off, the one behind shows.
  const [peeking, setPeeking] = useState(false);
  // Set when they try to pick too early; cleared once they switch.
  const [tooEarly, setTooEarly] = useState(false);
  const header = useRef<HTMLDivElement | null>(null);
  const swipers = useRef<(SwipeCardHandle | null)[]>([]);
  const canVote = !oneAtATime || flipped;
  // Gone after a while, or replaced by the next vote's.
  const [lastVote, setLastVote] = useUndoable<LastVote>();

  // seenBoth: a pair given back by Undo, already looked at.
  const showPair = useCallback(
    (pair: ComparisonPair, seenBoth = false) => {
      if (user) setKarma(pair.voter_karma);
      shownAt.current = performance.now();
      setMyFeedback({});
      setJustSent(null);
      setShown(0);
      setFlipped(seenBoth);
      setTooEarly(false);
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

  const show = (index: 0 | 1) => {
    if (index === shown) return;
    setShown(index);
    setFlipped(true);
    setTooEarly(false);
    // Switched from below the card: start the other one from its top,
    // header included.
    const top = header.current?.getBoundingClientRect().top;
    if (top !== undefined && top < 0) header.current?.scrollIntoView({ block: "start" });
  };

  const signUp = () => navigate("/login", { state: SIGNUP_STATE });

  // line: what the vote was, for the Undo beside it.
  const handlePick = async (pair: ComparisonPair, winnerId: string, loserId: string, line: string, draw = false) => {
    setSubmitting(true);
    setLastVote(null);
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
      setLastVote({ line });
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

  const undo = async () => {
    setSubmitting(true);
    try {
      const pair = await undoComparison(asGuest);
      setLastVote(null);
      showPair(pair, true);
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
  const pick = (index: 0 | 1) => {
    const line = pickedLine(names, index);
    return index === 0
      ? handlePick(pair, profile_a.id, profile_b.id, line)
      : handlePick(pair, profile_b.id, profile_a.id, line);
  };
  const tie = () => handlePick(pair, profile_a.id, profile_b.id, pickedLine(names, null), true);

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
          Which do you prefer?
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
        {lastVote && (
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
      {!oneAtATime && nudge}
      {oneAtATime && (
        // Who's in the pair, and which has been seen. Tapping one shows it.
        <Stack
          ref={header}
          direction="row"
          spacing={1.5}
          alignItems="center"
          justifyContent="center"
          role="tablist"
          aria-label="Profile showing"
          sx={{ alignSelf: "center", maxWidth: "100%" }}
        >
          {([0, 1] as const).map((index) => {
            const profile = index === 0 ? profile_a : profile_b;
            const cover = profile.photos[0];
            const active = index === shown;
            return (
              <Fragment key={index}>
                {index === 1 && (
                  <Typography variant="body2" color="text.secondary">
                    vs
                  </Typography>
                )}
                <ButtonBase
                  role="tab"
                  aria-selected={active}
                  data-track="compare_flip"
                  data-track-via="header"
                  onClick={() => show(index)}
                  sx={{
                    minWidth: 0,
                    gap: 0.75,
                    py: 0.375,
                    pl: 0.375,
                    pr: 1.25,
                    borderRadius: 999,
                    border: 1,
                    borderColor: active ? "text.primary" : "divider",
                    bgcolor: active ? "action.selected" : "transparent",
                    color: active ? "text.primary" : "text.secondary",
                    typography: "body2",
                  }}
                >
                  <Box sx={{ width: 28, height: 28, borderRadius: "50%", overflow: "hidden", flexShrink: 0, bgcolor: "grey.300" }}>
                    {cover && <AuthImage photoId={cover.photo_id} sx={{ width: "100%", height: "100%" }} />}
                  </Box>
                  <Box component="span" sx={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {tabLabel(names, index)}
                  </Box>
                  {(index === 0 || flipped) && <CheckIcon sx={{ fontSize: 16 }} aria-label="seen" />}
                </ButtonBase>
              </Fragment>
            );
          })}
        </Stack>
      )}
      {/* One at a time, both cards share a grid cell, the one behind hidden
          unless the front is being dragged. The cell is as tall as the longer
          card, so switching never runs out of page to scroll. */}
      <Box
        sx={
          oneAtATime
            ? { display: "grid", gridTemplateColumns: "minmax(0, 1fr)", justifyItems: "center", alignItems: "start" }
            : { display: "flex", gap: 4, justifyContent: "center", alignItems: "flex-start" }
        }
      >
        {([profile_a, profile_b] as const).map((profile, i) => {
          const index = i as 0 | 1;
          const other = index === 0 ? 1 : 0;
          const side = index === 0 ? "first" : "second";
          const front = index === shown;
          const sentHere = justSent?.profile_id === profile.id ? justSent : null;
          const feedbackLink = sentHere ? (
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
          return (
            <Stack
              key={profile.id}
              spacing={2}
              alignItems="center"
              sx={{
                width: "100%",
                maxWidth: 380,
                opacity: submitting ? 0.6 : 1,
                ...(oneAtATime && {
                  gridArea: "1 / 1",
                  zIndex: front ? 1 : 0,
                  visibility: front || peeking ? "visible" : "hidden",
                }),
              }}
            >
              {oneAtATime ? (
                <>
                  <Box
                    sx={{
                      width: "100%",
                      display: "flex",
                      justifyContent: "center",
                      transform: front ? undefined : "scale(0.95)",
                      transformOrigin: "top center",
                    }}
                  >
                    <SwipeCard
                      ref={(handle) => {
                        swipers.current[index] = handle;
                      }}
                      front={front}
                      canRight={flipped}
                      disabled={submitting || !front}
                      onDragging={setPeeking}
                      onLeft={(byGesture) => {
                        if (byGesture) track("click", { target: "compare_flip", side, via: "swipe" });
                        show(other);
                      }}
                      onRight={(byGesture) => {
                        if (byGesture) track("click", { target: "vote_pick", side, via: "swipe" });
                        pick(index);
                      }}
                      onRightRefused={() => setTooEarly(true)}
                    >
                      <ProfileCard profile={profile} reportable={!!user} onReported={() => loadNextPair()} />
                    </SwipeCard>
                  </Box>
                  {/* Only the front card's buttons, even while the one behind shows. */}
                  <Stack spacing={1.5} alignItems="center" sx={{ visibility: front ? "visible" : "hidden" }}>
                    <Stack direction="row" spacing={3} alignItems="center">
                      <IconButton
                        aria-label={`See ${tabLabel(names, other)}`}
                        disabled={submitting}
                        data-track="compare_flip"
                        data-track-side={side}
                        onClick={() => swipers.current[index]?.swipe("left")}
                        sx={{ ...ROUND, width: 56, height: 56 }}
                      >
                        <SwapHorizIcon sx={{ fontSize: 28 }} />
                      </IconButton>
                      {/* An equals sign over "Tie". Like the heart, it needs both seen. */}
                      <IconButton
                        aria-label="Tie, can't decide"
                        disabled={submitting}
                        data-track={canVote ? "vote_tie" : "vote_tie_early"}
                        onClick={() => (canVote ? tie() : setTooEarly(true))}
                        sx={{
                          ...ROUND,
                          width: 64,
                          height: 64,
                          flexDirection: "column",
                          color: "primary.main",
                          opacity: canVote ? 1 : 0.55,
                        }}
                      >
                        <DragHandleIcon sx={{ fontSize: 30, mt: -0.5 }} />
                        <Box component="span" sx={{ fontSize: 13, fontWeight: 700, lineHeight: 1, mt: -0.5 }}>
                          Tie
                        </Box>
                      </IconButton>
                      {/* The button version of a swipe right. */}
                      <IconButton
                        aria-label={pickLabel(names, index)}
                        disabled={submitting}
                        data-track={canVote ? "vote_pick" : "vote_pick_early"}
                        data-track-side={side}
                        onClick={() => swipers.current[index]?.swipe("right")}
                        sx={{ ...ROUND, width: 72, height: 72, color: HEART, opacity: canVote ? 1 : 0.55 }}
                      >
                        <FavoriteIcon sx={{ fontSize: 36 }} />
                      </IconButton>
                    </Stack>
                    <Typography variant="body2" color={tooEarly ? "text.primary" : "text.secondary"} aria-live="polite">
                      {tooEarly ? seeOtherFirst(names, index) : swipeHint(names, index, flipped)}
                    </Typography>
                    {feedbackLink}
                  </Stack>
                </>
              ) : (
                <>
                  <ProfileCard profile={profile} reportable={!!user} onReported={() => loadNextPair()} />
                  {/* No swipe to go with it here, so it says what it does. */}
                  <Button
                    variant="contained"
                    color="secondary"
                    size="large"
                    fullWidth
                    disabled={submitting}
                    startIcon={<FavoriteIcon />}
                    data-track="vote_pick"
                    data-track-side={side}
                    onClick={() => pick(index)}
                  >
                    {pickLabel(names, index)}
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
          <Button
            variant="outlined"
            size="large"
            disabled={submitting}
            startIcon={<DragHandleIcon />}
            data-track="vote_tie"
            onClick={tie}
          >
            Tie / can't decide
          </Button>
        </Box>
      )}
      {oneAtATime && nudge}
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
