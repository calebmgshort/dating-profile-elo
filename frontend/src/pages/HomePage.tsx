import AddIcon from "@mui/icons-material/Add";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Grid from "@mui/material/Grid";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { type ReactNode, useEffect, useState } from "react";
import { Link as RouterLink, useLocation, useNavigate } from "react-router-dom";

import { useAboutYou } from "../aboutYou";
import { ageOn } from "../age";
import {
  ApiError,
  FEEDBACK_RULE,
  type FeedbackThread,
  type Profile,
  createProfile,
  duplicateProfile,
  listFeedbackThreads,
  listMyProfiles,
} from "../api";
import { useAuth } from "../AuthContext";
import AuthImage from "../components/AuthImage";
import GettingStarted, { checklistHidden, gettingStartedSteps } from "../components/GettingStarted";
import PhotoLibraryDialog from "../components/PhotoLibraryDialog";
import ConfidenceBar from "../ConfidenceBar";
import { CONFIDENCE_INTERVAL_STD_DEVS } from "../elo";
import { displayRank, rankLabel } from "../ranking";
import { ago } from "../time";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

// How many feedback threads Home lists before "See all feedback".
const FEEDBACK_SHOWN = 5;

function Cover({ profile, width }: { profile: Profile; width: number }) {
  const cover = profile.photos[0];
  return (
    <Box sx={{ width, aspectRatio: "3 / 4", flexShrink: 0, borderRadius: 1, overflow: "hidden", bgcolor: "grey.100" }}>
      {cover && <AuthImage photoId={cover.photo_id} sx={{ width: "100%", height: "100%" }} />}
    </Box>
  );
}

function DuplicateButton({ busy, onClick }: { busy: boolean; onClick: () => void }) {
  return (
    <Tooltip title="Duplicate into a new draft">
      <span>
        <IconButton size="small" aria-label="Duplicate" disabled={busy} data-track="home_duplicate" onClick={onClick}>
          {busy ? <CircularProgress size={18} /> : <ContentCopyIcon fontSize="small" />}
        </IconButton>
      </span>
    </Tooltip>
  );
}

/** A submitted profile: its number, confidence bar and what's feeding it votes. */
function RatedCard(props: { profile: Profile; feedback: number; duplicating: boolean; onDuplicate: () => void }) {
  const { profile, feedback } = props;
  const navigate = useNavigate();
  const { ranking } = profile;
  const display = ranking && ranking.total_profiles > 1 ? displayRank(ranking) : undefined;

  return (
    <Card variant="outlined">
      <CardActionArea data-track="home_open_profile" onClick={() => navigate(`/profiles/${profile.id}`)}>
        <Stack direction="row" spacing={1.5} sx={{ p: 1.5, pb: 0.5 }}>
          <Cover profile={profile} width={60} />
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Stack direction="row" spacing={1} alignItems="center">
              <Typography fontWeight={600} noWrap>
                {profile.label}
              </Typography>
              {display && (
                <Tooltip title={rankLabel(profile) ?? ""}>
                  <Chip
                    size="small"
                    color={display.masked ? "default" : "primary"}
                    variant={display.masked ? "outlined" : "filled"}
                    label={display.masked ? "Bottom 50%" : `Top ${display.topPercent}%`}
                  />
                </Tooltip>
              )}
              <Typography variant="h6" sx={{ ml: "auto !important" }}>
                {Math.round(profile.elo)}
              </Typography>
            </Stack>
            {ranking && (
              <ConfidenceBar
                elo={profile.elo}
                margin={CONFIDENCE_INTERVAL_STD_DEVS * profile.rating_deviation}
                scaleMin={ranking.global_min_elo}
                scaleMax={ranking.global_max_elo}
                topPercentBest={display?.topPercentBest}
                topPercentWorst={display?.topPercentWorst}
              />
            )}
            <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
              {plural(profile.games_played, "vote")}
              {profile.funding && ` · ${profile.votes_remaining} left`}
              {feedback > 0 && ` · ${feedback} feedback`}
            </Typography>
          </Box>
        </Stack>
      </CardActionArea>
      {/* Outside the action area, so these don't also open the profile. */}
      <Stack direction="row" alignItems="center" spacing={1} sx={{ px: 1.5, pb: 0.5, minHeight: 36 }}>
        {!profile.funding && (
          <>
            <Typography variant="body2" color="warning.main">
              No votes allocated
            </Typography>
            <Button
              size="small"
              component={RouterLink}
              to={`/profiles/${profile.id}#votes`}
              data-track="home_add_votes"
            >
              Add votes
            </Button>
          </>
        )}
        <Box sx={{ ml: "auto !important" }}>
          <DuplicateButton busy={props.duplicating} onClick={props.onDuplicate} />
        </Box>
      </Stack>
    </Card>
  );
}

function DraftCard(props: { profile: Profile; duplicating: boolean; onDuplicate: () => void }) {
  const { profile } = props;
  const navigate = useNavigate();
  return (
    <Card variant="outlined">
      <Stack direction="row" alignItems="center">
        <CardActionArea data-track="home_open_draft" onClick={() => navigate(`/profiles/${profile.id}`)}>
          <Stack direction="row" spacing={1.5} alignItems="center" sx={{ p: 1.5 }}>
            <Cover profile={profile} width={42} />
            <Box sx={{ minWidth: 0 }}>
              <Typography fontWeight={600} noWrap>
                {profile.label}
              </Typography>
              <Typography variant="body2" color="text.secondary">
                {plural(profile.photos.length, "photo")} · edited {ago(profile.updated_at)}
              </Typography>
            </Box>
          </Stack>
        </CardActionArea>
        <Box sx={{ px: 1 }}>
          <DuplicateButton busy={props.duplicating} onClick={props.onDuplicate} />
        </Box>
      </Stack>
    </Card>
  );
}

type Which = "received" | "given";

/** A short list of recent feedback; each item opens its thread on /feedback. */
function FeedbackPanel({ threads, error }: { threads: Record<Which, FeedbackThread[] | null>; error: boolean }) {
  const [which, setWhich] = useState<Which>("received");
  const shown = threads[which];
  const unread = threads.received?.filter((t) => t.unread).length ?? 0;

  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 1, minHeight: 40 }}>
        <Typography variant="h5" sx={{ mr: "auto !important" }}>
          Feedback
        </Typography>
        <ToggleButtonGroup
          size="small"
          exclusive
          value={which}
          onChange={(_, value: Which | null) => value && setWhich(value)}
        >
          <ToggleButton value="received" data-track="home_feedback_received" sx={{ textTransform: "none", py: 0.25 }}>
            Received{unread > 0 && ` · ${unread} new`}
          </ToggleButton>
          <ToggleButton value="given" data-track="home_feedback_given" sx={{ textTransform: "none", py: 0.25 }}>
            Given
          </ToggleButton>
        </ToggleButtonGroup>
      </Stack>

      {error ? (
        <Alert severity="error">Couldn't load your feedback</Alert>
      ) : !shown ? (
        <Box display="flex" justifyContent="center" py={3}>
          <CircularProgress size={28} />
        </Box>
      ) : shown.length === 0 ? (
        <Stack spacing={1} sx={{ py: 1 }}>
          <Typography color="text.secondary">
            {which === "received" ? "No feedback on your profiles yet." : "You haven't given any feedback yet."}
          </Typography>
          {which === "received" && (
            <Typography variant="body2" color="text.secondary">
              {FEEDBACK_RULE}
            </Typography>
          )}
          <Box>
            <Button component={RouterLink} to="/give-feedback" variant="outlined" size="small" data-track="home_give_feedback">
              Give feedback
            </Button>
          </Box>
        </Stack>
      ) : (
        <>
          <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0 }}>
            {shown.slice(0, FEEDBACK_SHOWN).map((thread) => (
              <Box component="li" key={thread.entry.id} sx={{ borderBottom: 1, borderColor: "divider" }}>
                <Link
                  component={RouterLink}
                  to={`/feedback?tab=${which}&thread=${thread.entry.id}`}
                  color="inherit"
                  underline="none"
                  data-track="home_feedback_open"
                  sx={{ display: "flex", gap: 1.5, py: 1.25, px: 0.5, "&:hover": { bgcolor: "action.hover" } }}
                >
                  <Box
                    aria-label={thread.unread ? "Unread" : undefined}
                    sx={{
                      width: 8,
                      height: 8,
                      mt: 0.75,
                      flexShrink: 0,
                      borderRadius: "50%",
                      bgcolor: thread.unread ? "primary.main" : "transparent",
                    }}
                  />
                  <Box sx={{ minWidth: 0 }}>
                    <Typography variant="body2" color="text.secondary" noWrap>
                      {which === "received"
                        ? `On ${thread.profile_label || "your profile"}`
                        : thread.owner_username
                          ? `On ${thread.owner_username}'s profile`
                          : "On a profile"}
                      {" · "}
                      {ago(thread.last_activity)}
                      {thread.replies.length > 0 &&
                        ` · ${thread.replies.length} ${thread.replies.length === 1 ? "reply" : "replies"}`}
                    </Typography>
                    <Typography
                      variant="body2"
                      fontWeight={thread.unread ? 600 : 400}
                      sx={{ display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}
                    >
                      {thread.entry.text ?? "Removed"}
                    </Typography>
                  </Box>
                </Link>
              </Box>
            ))}
          </Box>
          <Link
            component={RouterLink}
            to={`/feedback?tab=${which}`}
            data-track="home_feedback_all"
            sx={{ display: "inline-block", mt: 1.5 }}
          >
            See all feedback →
          </Link>
        </>
      )}
    </Box>
  );
}

/** Home for a logged-in user: their profiles and the latest feedback. */
export default function HomePage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, refreshUser } = useAuth();
  const { askAboutYou } = useAboutYou();
  // Arrived from the link in the verification email, or from setting a new
  // password with the one in the reset email.
  const [emailConfirmed, setEmailConfirmed] = useState(false);
  const [passwordReset, setPasswordReset] = useState(false);
  // Show it, then drop it from history so a reload doesn't say it again.
  useEffect(() => {
    const state = location.state as { emailConfirmed?: boolean; passwordReset?: boolean } | null;
    if (state?.emailConfirmed || state?.passwordReset) {
      setEmailConfirmed(!!state.emailConfirmed);
      setPasswordReset(!!state.passwordReset);
      navigate(location.pathname, { replace: true, state: null });
    }
  }, [location.state, location.pathname, navigate]);
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [threads, setThreads] = useState<Record<Which, FeedbackThread[] | null>>({ received: null, given: null });
  const [feedbackError, setFeedbackError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [photosOpen, setPhotosOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [creating, setCreating] = useState(false);
  const [duplicatingId, setDuplicatingId] = useState<string | null>(null);
  const [checklistHiddenNow, setChecklistHiddenNow] = useState(() => (user ? checklistHidden(user.id) : false));

  useEffect(() => {
    listMyProfiles()
      .then(setProfiles)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load profiles"));
    Promise.all([listFeedbackThreads("received"), listFeedbackThreads("given")])
      .then(([received, given]) => setThreads({ received, given }))
      .catch(() => setFeedbackError(true));
    // Voting earns karma, so the wallet may have changed since it was read.
    refreshUser().catch(() => {});
  }, [refreshUser]);

  const create = async () => {
    setCreating(true);
    setError(null);
    try {
      // Start from the user's own age; they can change it in the editor.
      const age = user?.birth_date ? ageOn(user.birth_date, new Date()) : null;
      const profile = await createProfile(label.trim(), { age });
      navigate(`/profiles/${profile.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create profile");
      setCreating(false);
    }
  };

  const duplicate = async (id: string) => {
    setDuplicatingId(id);
    setError(null);
    try {
      const copy = await duplicateProfile(id);
      navigate(`/profiles/${copy.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not duplicate profile");
      setDuplicatingId(null);
    }
  };

  const openNew = async () => {
    // A profile starts from its owner's gender and age.
    if (!(await askAboutYou("new_profile"))) return;
    setLabel("");
    setDialogOpen(true);
  };

  if (!profiles && !error) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", mt: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const drafts = profiles?.filter((p) => p.status === "draft") ?? [];
  const rated = profiles?.filter((p) => p.status !== "draft") ?? [];
  const feedbackOn = (id: string) => threads.received?.filter((t) => t.entry.profile_id === id).length ?? 0;

  const givenFeedback = (threads.given?.length ?? 0) > 0;
  // A new account sees only the checklist; it has nothing else to show yet.
  const showChecklist =
    !checklistHiddenNow &&
    user !== null &&
    profiles !== null &&
    gettingStartedSteps({ user, profiles, givenFeedback, onNewProfile: () => {}, onAboutYou: () => {} }) !== null;

  const photosButton = (
    <Button startIcon={<PhotoLibraryIcon />} data-track="home_photos" onClick={() => setPhotosOpen(true)}>
      Photos
    </Button>
  );

  const section = (title: string, cards: ReactNode[]) =>
    cards.length > 0 && (
      <Box>
        <Typography variant="overline" color="text.secondary">
          {title}
        </Typography>
        <Stack spacing={1.5} sx={{ mt: 0.5 }}>
          {cards}
        </Stack>
      </Box>
    );

  return (
    <>
      {passwordReset && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setPasswordReset(false)}>
          Your password is changed. You've been logged out everywhere else.
        </Alert>
      )}
      {emailConfirmed && (
        <Alert severity="success" sx={{ mb: 2 }} onClose={() => setEmailConfirmed(false)}>
          Your email address is confirmed. You can now vote, submit profiles and give feedback.
        </Alert>
      )}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      {showChecklist && user && profiles && (
        <GettingStarted
          user={user}
          profiles={profiles}
          givenFeedback={givenFeedback}
          onNewProfile={openNew}
          onAboutYou={() => askAboutYou("checklist")}
          onHide={() => setChecklistHiddenNow(true)}
        />
      )}

      {profiles?.length === 0 && showChecklist ? null : (
        profiles && (
          <Grid container spacing={4}>
            <Grid item xs={12} md={7}>
              <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 1, minHeight: 40 }}>
                <Typography variant="h5" sx={{ mr: "auto !important" }}>
                  Your profiles
                </Typography>
                {photosButton}
                <Button variant="contained" startIcon={<AddIcon />} data-track="home_new" onClick={openNew}>
                  New profile
                </Button>
              </Stack>
              <Stack spacing={3}>
                {section(
                  "Being rated",
                  rated.map((profile) => (
                    <RatedCard
                      key={profile.id}
                      profile={profile}
                      feedback={feedbackOn(profile.id)}
                      duplicating={duplicatingId === profile.id}
                      onDuplicate={() => duplicate(profile.id)}
                    />
                  )),
                )}
                {section(
                  "Drafts",
                  drafts.map((profile) => (
                    <DraftCard
                      key={profile.id}
                      profile={profile}
                      duplicating={duplicatingId === profile.id}
                      onDuplicate={() => duplicate(profile.id)}
                    />
                  )),
                )}
              </Stack>
            </Grid>
            <Grid item xs={12} md={5}>
              <FeedbackPanel threads={threads} error={feedbackError} />
            </Grid>
          </Grid>
        )
      )}

      <PhotoLibraryDialog open={photosOpen} onClose={() => setPhotosOpen(false)} />

      <Dialog open={dialogOpen} onClose={() => setDialogOpen(false)} fullWidth maxWidth="xs">
        <DialogTitle>New profile</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Give it a private label so you can tell your variants apart. Only you see this.
          </Typography>
          <TextField
            autoFocus
            fullWidth
            label="Label"
            placeholder="e.g. outdoorsy photos first"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && label.trim()) create();
            }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            disabled={!label.trim() || creating}
            data-track="home_new_create"
            onClick={create}
          >
            Create
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
