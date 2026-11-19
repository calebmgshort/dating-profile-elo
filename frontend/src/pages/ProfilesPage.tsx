import AddIcon from "@mui/icons-material/Add";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import CardActions from "@mui/material/CardActions";
import CardContent from "@mui/material/CardContent";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { ageOn } from "../age";
import {
  ApiError,
  STATUS_LABELS,
  type Profile,
  createProfile,
  duplicateProfile,
  listMyProfiles,
  updateProfile,
} from "../api";
import AuthImage from "../components/AuthImage";
import RatingSummary from "../components/RatingSummary";

function ProfileRow({
  profile,
  duplicating,
  onDuplicate,
  outOfKarma,
  onActiveChange,
}: {
  profile: Profile;
  duplicating: boolean;
  onDuplicate: () => void;
  outOfKarma: boolean;
  onActiveChange: (active: boolean) => void;
}) {
  const navigate = useNavigate();
  const cover = profile.photos[0];
  const inPool = profile.status === "submitted";

  return (
    <Card variant="outlined">
      <CardActionArea data-track="profiles_open" onClick={() => navigate(`/profiles/${profile.id}`)}>
        <Stack direction="row">
          <Box sx={{ width: 96, height: 128, flexShrink: 0, bgcolor: "grey.100" }}>
            {cover && <AuthImage photoId={cover.photo_id} sx={{ width: "100%", height: "100%" }} />}
          </Box>
          <CardContent sx={{ flex: 1 }}>
            <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
              <Typography variant="h6">{profile.label}</Typography>
              <Chip
                size="small"
                color={profile.status === "submitted" ? "primary" : "default"}
                variant={profile.status === "draft" ? "outlined" : "filled"}
                label={STATUS_LABELS[profile.status]}
              />
            </Stack>
            <Typography variant="body2" color="text.secondary">
              {profile.display_name || "No name"}
              {profile.age ? `, ${profile.age}` : ""} · {profile.photos.length} photo
              {profile.photos.length === 1 ? "" : "s"}
            </Typography>
            {profile.status === "draft" && (
              <Typography variant="caption" color="text.secondary">
                Updated {new Date(profile.updated_at).toLocaleDateString()}
              </Typography>
            )}
          </CardContent>
        </Stack>
      </CardActionArea>
      {/* Outside the action area: the summary has its own help button. */}
      {profile.status !== "draft" && (
        <CardContent sx={{ pt: 1, pb: 0 }}>
          <RatingSummary profile={profile} />
        </CardContent>
      )}
      <CardActions sx={{ justifyContent: "flex-end" }}>
        {inPool && (
          <Tooltip
            title={
              profile.is_active
                ? outOfKarma
                  ? "You're out of karma, so this profile isn't being prioritized. Vote on other profiles to earn more."
                  : "Your karma is spent getting this profile votes: 1 per vote it receives."
                : "Paused: no karma is spent on it. It still gets occasional votes."
            }
          >
            <FormControlLabel
              sx={{ mr: "auto", ml: 0.5 }}
              control={
                <Switch
                  size="small"
                  checked={profile.is_active}
                  data-track="profiles_toggle_active"
                  onChange={(e) => onActiveChange(e.target.checked)}
                />
              }
              label={<Typography variant="body2">Spend karma here</Typography>}
            />
          </Tooltip>
        )}
        <Button
          size="small"
          startIcon={<ContentCopyIcon />}
          disabled={duplicating}
          data-track="profiles_duplicate"
          onClick={onDuplicate}
        >
          {duplicating ? "Duplicating…" : "Duplicate"}
        </Button>
      </CardActions>
    </Card>
  );
}

export default function ProfilesPage() {
  const navigate = useNavigate();
  const { user, refreshUser } = useAuth();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [label, setLabel] = useState("");
  const [creating, setCreating] = useState(false);
  const [duplicatingId, setDuplicatingId] = useState<string | null>(null);

  useEffect(() => {
    listMyProfiles()
      .then(setProfiles)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load profiles"));
    // Other people's votes spend this user's karma, so it may have changed.
    refreshUser().catch(() => {});
  }, [refreshUser]);

  const setActive = async (id: string, active: boolean) => {
    setError(null);
    try {
      const updated = await updateProfile(id, { is_active: active });
      setProfiles((current) => current?.map((p) => (p.id === id ? updated : p)) ?? null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update profile");
    }
  };

  const create = async () => {
    setCreating(true);
    setError(null);
    try {
      // Start from the user's own age; they can change it in the editor.
      const age = user ? ageOn(user.birth_date, new Date()) : null;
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

  if (!profiles && !error) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", mt: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  const drafts = profiles?.filter((p) => p.status === "draft") ?? [];
  const rated = profiles?.filter((p) => p.status !== "draft") ?? [];

  const section = (title: string, items: Profile[], empty: string) => (
    <Box>
      <Typography variant="overline" color="text.secondary">
        {title}
      </Typography>
      <Stack spacing={2} sx={{ mt: 1 }}>
        {items.map((profile) => (
          <ProfileRow
            key={profile.id}
            profile={profile}
            duplicating={duplicatingId === profile.id}
            onDuplicate={() => duplicate(profile.id)}
            outOfKarma={(user?.karma ?? 0) < 1}
            onActiveChange={(active) => setActive(profile.id, active)}
          />
        ))}
        {items.length === 0 && <Typography color="text.secondary">{empty}</Typography>}
      </Stack>
    </Box>
  );

  return (
    <Box sx={{ maxWidth: 720, mx: "auto" }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
        <Typography variant="h4">Your profiles</Typography>
        <Button
          variant="contained"
          startIcon={<AddIcon />}
          data-track="profiles_new"
          onClick={() => {
            setLabel("");
            setDialogOpen(true);
          }}
        >
          New profile
        </Button>
      </Stack>

      <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
        Build a profile as a draft, then submit it for rating. Submitted profiles are locked so
        every vote judges the same thing — to try a change, duplicate one into a new draft. Keep
        several variants (different cover photo, different bio) and see which ranks higher.
      </Typography>

      {user && user.karma < 1 && rated.some((p) => p.status === "submitted" && p.is_active) && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          You're out of karma, so your profiles aren't being shown to voters first. Each vote you
          cast earns 1 karma.
        </Alert>
      )}

      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}

      <Stack spacing={4}>
        {section("Drafts", drafts, "No drafts. Create a new profile, or duplicate one to edit it.")}
        {section("Submitted for rating", rated, "Nothing submitted for rating yet.")}
      </Stack>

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
            data-track="profiles_new_create"
            onClick={create}
          >
            Create
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
