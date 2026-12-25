import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import FullscreenIcon from "@mui/icons-material/Fullscreen";
import LockIcon from "@mui/icons-material/Lock";
import SendIcon from "@mui/icons-material/Send";
import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Alert from "@mui/material/Alert";
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Divider from "@mui/material/Divider";
import Fab from "@mui/material/Fab";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import Snackbar from "@mui/material/Snackbar";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link as RouterLink, useLocation, useNavigate, useParams } from "react-router-dom";

import {
  ApiError,
  type CardFields,
  GENDER_LABELS,
  type Gender,
  type Profile,
  STATUS_LABELS,
  type Currency,
  allocateVotes,
  deleteProfile,
  duplicateProfile,
  getProfile,
  listVersions,
  submitProfile,
  takeBackVotes,
  updateAccount,
  updateProfile,
  voteCost,
} from "../api";
import { useAuth } from "../AuthContext";
import { useKarmaRules } from "../karmaRules";
import { type StoreSource, storeLink } from "../store";
import { LANGUAGES, MAX_LANGUAGES } from "../languages";
import { cmToFeetInches, feetInchesToCm, setHeightUnit, useHeightUnit } from "../height";
import ProfileCard from "../components/ProfileCard";
import ProfileFeedbackPanel from "../components/ProfileFeedbackPanel";
import ProfilePhotoPicker from "../components/ProfilePhotoPicker";
import ProfilePreviewDialog from "../components/ProfilePreviewDialog";
import RatingSummary from "../components/RatingSummary";

const INTENT = [
  "Long-term partner",
  "Long-term, open to short",
  "Short-term, open to long",
  "Short-term fun",
  "Still figuring it out",
];
const FREQUENCY = ["Yes", "Sometimes", "No"];
const KIDS = ["Have kids", "Want kids", "Don't want kids", "Open to kids", "Not sure"];
const POLITICS = ["Liberal", "Moderate", "Conservative", "Apolitical", "Other"];

type FormState = {
  label: string;
  display_name: string;
  gender: Gender | "";
  age: string;
  height_cm: string;
  // Imperial entry boxes; height_cm stays the source of truth.
  height_ft: string;
  height_in: string;
  city: string;
  relationship_intent: string;
  drinking: string;
  smoking: string;
  kids: string;
  religion: string;
  politics: string;
  languages: string[];
  bio: string;
};

function toForm(p: Profile): FormState {
  return {
    label: p.label,
    display_name: p.display_name,
    gender: p.gender ?? "",
    age: p.age?.toString() ?? "",
    height_cm: p.height_cm?.toString() ?? "",
    ...feetInchesFields(p.height_cm),
    city: p.city ?? "",
    relationship_intent: p.relationship_intent ?? "",
    drinking: p.drinking ?? "",
    smoking: p.smoking ?? "",
    kids: p.kids ?? "",
    religion: p.religion ?? "",
    politics: p.politics ?? "",
    languages: p.languages,
    bio: p.bio,
  };
}

function feetInchesFields(cm: number | null): { height_ft: string; height_in: string } {
  if (cm == null) return { height_ft: "", height_in: "" };
  const { feet, inches } = cmToFeetInches(cm);
  return { height_ft: feet.toString(), height_in: inches.toString() };
}

function toFields(f: FormState): CardFields & { label: string } {
  const num = (s: string) => {
    const n = parseInt(s, 10);
    return Number.isFinite(n) ? n : null;
  };
  const str = (s: string) => (s.trim() ? s.trim() : null);
  return {
    label: f.label.trim(),
    display_name: f.display_name.trim(),
    gender: f.gender || null,
    age: num(f.age),
    height_cm: num(f.height_cm),
    city: str(f.city),
    relationship_intent: str(f.relationship_intent),
    drinking: str(f.drinking),
    smoking: str(f.smoking),
    kids: str(f.kids),
    religion: str(f.religion),
    politics: str(f.politics),
    languages: f.languages,
    bio: f.bio,
  };
}

// Mirrors the backend's missing_for_submission, so the button can explain
// itself before the user tries.
function missingForSubmission(p: Profile): string[] {
  const missing = [];
  if (!p.display_name.trim()) missing.push("a name");
  if (p.gender == null) missing.push("a gender");
  if (p.age == null) missing.push("an age");
  else if (p.age < 18) missing.push("an age of at least 18");
  if (p.photos.length === 0) missing.push("at least one photo");
  return missing;
}

// Whether any of the fields under "More details" is filled in.
function hasDetails(p: Profile): boolean {
  return (
    [p.city, p.relationship_intent, p.drinking, p.smoking, p.kids, p.religion, p.politics].some(Boolean) ||
    p.height_cm != null ||
    p.languages.length > 0
  );
}

export default function ProfileEditPage() {
  const { profileId } = useParams<{ profileId: string }>();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    if (!profileId) return;
    setProfile(null);
    getProfile(profileId)
      .then(setProfile)
      .catch((err) => setLoadError(err instanceof ApiError ? err.message : "Could not load profile"));
  }, [profileId]);

  if (loadError) {
    return (
      <Box sx={{ maxWidth: 600, mx: "auto" }}>
        <Alert severity="error">{loadError}</Alert>
      </Box>
    );
  }

  if (!profile) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", mt: 8 }}>
        <CircularProgress />
      </Box>
    );
  }

  return profile.status === "draft" ? (
    <DraftEditor key={profile.id} profile={profile} onChange={setProfile} />
  ) : (
    <LockedProfile key={profile.id} profile={profile} onChange={setProfile} />
  );
}

/** Title row, the two-column layout with the card on the right (sticky on
 *  desktop, a full-screen preview button on mobile). */
function ProfileLayout({
  profile,
  preview,
  previewTitle,
  children,
}: {
  profile: Profile;
  preview: Profile;
  previewTitle: string;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const [previewOpen, setPreviewOpen] = useState(false);

  return (
    <Box sx={{ maxWidth: 1100, mx: "auto" }}>
      <Stack direction="row" alignItems="center" spacing={1} sx={{ mb: 3 }}>
        <IconButton onClick={() => navigate("/")} aria-label="Back to Home">
          <ArrowBackIcon />
        </IconButton>
        <Typography variant="h5" fontWeight={700}>
          {profile.label}
        </Typography>
        <Chip
          size="small"
          color={profile.status === "submitted" ? "primary" : "default"}
          variant={profile.status === "draft" ? "outlined" : "filled"}
          icon={profile.status === "draft" ? undefined : <LockIcon />}
          label={STATUS_LABELS[profile.status]}
        />
      </Stack>

      <Box
        sx={{
          display: "grid",
          gap: 3,
          gridTemplateColumns: { xs: "1fr", md: "1fr 380px" },
          alignItems: "start",
        }}
      >
        <Stack spacing={3}>{children}</Stack>

        {/* Sticky card - desktop only. On mobile it becomes the floating
            button below, which opens the same full-screen view. */}
        <Box
          sx={{
            position: { md: "sticky" },
            top: 16,
            display: { xs: "none", md: "flex" },
            flexDirection: "column",
            alignItems: "center",
          }}
        >
          <Typography variant="overline" color="text.secondary">
            {previewTitle}
          </Typography>
          <Divider flexItem sx={{ mb: 2 }} />
          <Box sx={{ position: "relative", width: "100%", display: "flex", justifyContent: "center" }}>
            <ProfileCard key={preview.photos.map((p) => p.photo_id).join()} profile={preview} />
            <IconButton
              onClick={() => setPreviewOpen(true)}
              data-track="profile_edit_preview"
              aria-label="Expand preview"
              sx={{
                position: "absolute",
                top: 8,
                right: 8,
                bgcolor: "rgba(0,0,0,0.5)",
                color: "common.white",
                "&:hover": { bgcolor: "rgba(0,0,0,0.7)" },
              }}
            >
              <FullscreenIcon />
            </IconButton>
          </Box>
        </Box>
      </Box>

      <Fab
        color="primary"
        variant="extended"
        data-track="profile_edit_preview"
        onClick={() => setPreviewOpen(true)}
        sx={{ display: { xs: "flex", md: "none" }, position: "fixed", bottom: 16, right: 16 }}
      >
        <FullscreenIcon sx={{ mr: 1 }} />
        Preview
      </Fab>

      <ProfilePreviewDialog profile={preview} open={previewOpen} onClose={() => setPreviewOpen(false)} />
    </Box>
  );
}

function DraftEditor({ profile, onChange }: { profile: Profile; onChange: (p: Profile) => void }) {
  const navigate = useNavigate();
  const [form, setForm] = useState<FormState>(() => toForm(profile));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [confirmSubmit, setConfirmSubmit] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [duplicating, setDuplicating] = useState(false);
  const { user, refreshUser } = useAuth();
  const rules = useKarmaRules();
  const [useKarma, setUseKarma] = useState(true);
  // Optional fields start tucked away, unless this draft already has some.
  const [detailsOpen, setDetailsOpen] = useState(() => hasDetails(profile));

  const dirty = useMemo(() => JSON.stringify(toForm(profile)) !== JSON.stringify(form), [profile, form]);

  // Preview reflects unsaved text edits plus the always-current photos.
  const preview: Profile = useMemo(() => ({ ...profile, ...toFields(form) }), [profile, form]);
  // From the form, not the saved profile: Submit saves first.
  const missing = missingForSubmission(preview);

  const set = (key: keyof FormState) => (value: string) => setForm((f) => ({ ...f, [key]: value }));
  const heightUnit = useHeightUnit();

  const setCm = (value: string) => {
    const cm = parseInt(value, 10);
    setForm((f) => ({ ...f, height_cm: value, ...feetInchesFields(Number.isFinite(cm) ? cm : null) }));
  };
  const setFeetInches = (key: "height_ft" | "height_in") => (value: string) =>
    setForm((f) => {
      const next = { ...f, [key]: value };
      const feet = parseInt(next.height_ft, 10);
      const inches = parseInt(next.height_in, 10);
      const empty = !Number.isFinite(feet) && !Number.isFinite(inches);
      const cm = empty ? "" : feetInchesToCm(feet || 0, inches || 0).toString();
      return { ...next, height_cm: cm };
    });

  // The saved profile, or null if saving failed (the error is shown).
  const save = async (): Promise<Profile | null> => {
    if (!form.label.trim()) {
      setDetailsOpen(true);
      setError("Label cannot be empty");
      return null;
    }
    setSaving(true);
    setError(null);
    try {
      const updated = await updateProfile(profile.id, toFields(form));
      onChange(updated);
      setForm(toForm(updated));
      setSaved(true);
      return updated;
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save");
      return null;
    } finally {
      setSaving(false);
    }
  };

  // Submitting saves any changes first, rather than asking for a save.
  const startSubmit = async () => {
    if (dirty) {
      const updated = await save();
      if (!updated || missingForSubmission(updated).length > 0) return;
    }
    setConfirmSubmit(true);
  };

  const karmaCost = rules?.karma_per_vote_received ?? 2;
  const karmaVotes = Math.floor((user?.karma ?? 0) / karmaCost);

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      onChange(await submitProfile(profile.id, useKarma && karmaVotes > 0));
      // The wallet changed if karma went onto it.
      refreshUser().catch(() => {});
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit");
      setConfirmSubmit(false);
      setSubmitting(false);
    }
  };

  const remove = async () => {
    if (!window.confirm(`Delete draft "${profile.label}"? This cannot be undone.`)) return;
    try {
      await deleteProfile(profile.id);
      navigate("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete");
    }
  };

  // Copies the saved version, so unsaved edits have to be saved first.
  const duplicate = async () => {
    setDuplicating(true);
    setError(null);
    try {
      const copy = await duplicateProfile(profile.id);
      navigate(`/profiles/${copy.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not duplicate profile");
    } finally {
      setDuplicating(false);
    }
  };

  const selectField = (key: keyof FormState, label: string, options: string[]) => (
    <TextField select fullWidth label={label} value={form[key]} onChange={(e) => set(key)(e.target.value)}>
      <MenuItem value="">
        <em>Not set</em>
      </MenuItem>
      {options.map((o) => (
        <MenuItem key={o} value={o}>
          {o}
        </MenuItem>
      ))}
    </TextField>
  );

  return (
    <ProfileLayout profile={profile} preview={preview} previewTitle="Live preview">
      <Paper sx={{ p: 3 }}>
        <ProfilePhotoPicker profileId={profile.id} photos={profile.photos} onChange={onChange} />
      </Paper>

      <Paper sx={{ p: 3 }}>
        <Typography variant="subtitle1" fontWeight={600} gutterBottom>
          About you
        </Typography>
        <Stack spacing={2}>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
            <TextField
              label="Name"
              fullWidth
              value={form.display_name}
              onChange={(e) => set("display_name")(e.target.value)}
            />
            <TextField
              select
              label="Gender"
              sx={{ width: { sm: 160 }, flexShrink: 0 }}
              value={form.gender}
              onChange={(e) => set("gender")(e.target.value)}
            >
              {(Object.keys(GENDER_LABELS) as Gender[]).map((g) => (
                <MenuItem key={g} value={g}>
                  {GENDER_LABELS[g]}
                </MenuItem>
              ))}
            </TextField>
            <TextField
              label="Age"
              type="number"
              sx={{ width: { sm: 120 }, flexShrink: 0 }}
              value={form.age}
              onChange={(e) => set("age")(e.target.value)}
            />
          </Stack>
          <TextField
            label="Bio (optional)"
            multiline
            minRows={3}
            fullWidth
            placeholder="A few honest sentences about you."
            value={form.bio}
            onChange={(e) => set("bio")(e.target.value)}
            inputProps={{ maxLength: 500 }}
            helperText={`${form.bio.length}/500`}
          />
        </Stack>
      </Paper>

      <Accordion
        expanded={detailsOpen}
        onChange={(_, open) => setDetailsOpen(open)}
        disableGutters
        sx={{ "&:before": { display: "none" } }}
      >
        <AccordionSummary expandIcon={<ExpandMoreIcon />} data-track="profile_edit_details">
          <Box>
            <Typography variant="subtitle1" fontWeight={600}>
              More details (optional)
            </Typography>
            <Typography variant="body2" color="text.secondary">
              City, height, what you're looking for, lifestyle, languages, and a private label
            </Typography>
          </Box>
        </AccordionSummary>
        <AccordionDetails sx={{ px: 3, pb: 3 }}>
          <Stack spacing={2}>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              <TextField label="City" fullWidth value={form.city} onChange={(e) => set("city")(e.target.value)} />
            </Stack>
            <Stack direction="row" spacing={2} alignItems="center">
              {heightUnit === "cm" ? (
                <TextField
                  label="Height (cm)"
                  type="number"
                  sx={{ width: 140 }}
                  value={form.height_cm}
                  onChange={(e) => setCm(e.target.value)}
                />
              ) : (
                <>
                  <TextField
                    label="Height (ft)"
                    type="number"
                    sx={{ width: 110 }}
                    value={form.height_ft}
                    onChange={(e) => setFeetInches("height_ft")(e.target.value)}
                  />
                  <TextField
                    label="(in)"
                    type="number"
                    sx={{ width: 90 }}
                    value={form.height_in}
                    onChange={(e) => setFeetInches("height_in")(e.target.value)}
                  />
                </>
              )}
              <ToggleButtonGroup
                size="small"
                exclusive
                value={heightUnit}
                onChange={(_, next) => next && setHeightUnit(next)}
                aria-label="Height unit"
              >
                <ToggleButton value="cm">cm</ToggleButton>
                <ToggleButton value="ftin">ft/in</ToggleButton>
              </ToggleButtonGroup>
            </Stack>
            {selectField("relationship_intent", "Looking for", INTENT)}
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              {selectField("drinking", "Drinking", FREQUENCY)}
              {selectField("smoking", "Smoking", FREQUENCY)}
            </Stack>
            <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
              {selectField("kids", "Kids", KIDS)}
              {selectField("politics", "Politics", POLITICS)}
            </Stack>
            <TextField label="Religion" value={form.religion} onChange={(e) => set("religion")(e.target.value)} />
            <Autocomplete
              multiple
              freeSolo
              autoSelect
              filterSelectedOptions
              options={LANGUAGES}
              value={form.languages}
              onChange={(_, next) => {
                // Typed-in names are tidied and deduplicated like the backend does.
                const seen = new Set<string>();
                const languages = next
                  .map((l) => l.trim().replace(/\s+/g, " "))
                  .filter((l) => l && !seen.has(l.toLowerCase()) && seen.add(l.toLowerCase()))
                  .slice(0, MAX_LANGUAGES);
                setForm((f) => ({ ...f, languages }));
              }}
              renderInput={(params) => (
                <TextField
                  {...params}
                  label="Languages"
                  placeholder={form.languages.length < MAX_LANGUAGES ? "Pick or type a language" : undefined}
                  helperText={`Up to ${MAX_LANGUAGES}`}
                />
              )}
            />
            <TextField
              label="Label (private)"
              value={form.label}
              onChange={(e) => set("label")(e.target.value)}
              helperText="Only you see this — used to tell variants apart"
            />
          </Stack>
        </AccordionDetails>
      </Accordion>

      {error && <Alert severity="error">{error}</Alert>}

      <Stack direction="row" spacing={2} alignItems="center">
        <Button
          variant="contained"
          size="large"
          disabled={!dirty || saving}
          data-track="profile_edit_save"
          onClick={save}
        >
          {saving ? "Saving…" : dirty ? "Save changes" : "Saved"}
        </Button>
        <Box sx={{ flex: 1 }} />
        <Tooltip title={dirty ? "Save your changes first: the copy is made from the saved version" : ""}>
          <span>
            <Button
              startIcon={<ContentCopyIcon />}
              disabled={dirty || duplicating}
              data-track="profile_edit_duplicate_draft"
              onClick={duplicate}
            >
              {duplicating ? "Duplicating…" : "Duplicate"}
            </Button>
          </span>
        </Tooltip>
        <Button color="error" data-track="profile_edit_delete_draft" onClick={remove}>
          Delete draft
        </Button>
      </Stack>

      <Paper variant="outlined" sx={{ p: 3 }}>
        <Typography variant="subtitle1" fontWeight={600} gutterBottom>
          Submit for rating and feedback
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Submitting puts this profile in front of voters, head-to-head against other profiles
          (including your other variants), and starts its rating. People can also write feedback
          on it. It locks the profile for good, so everyone judges exactly the same thing.
        </Typography>
        {missing.length > 0 && (
          <Alert severity="info" sx={{ mb: 2 }}>
            Before submitting, add {missing.join(", ")}.
          </Alert>
        )}
        <Button
          variant="contained"
          startIcon={<SendIcon />}
          disabled={missing.length > 0 || saving}
          data-track="profile_edit_submit"
          onClick={startSubmit}
        >
          {saving ? "Saving…" : "Submit for rating and feedback"}
        </Button>
      </Paper>

      <Dialog open={confirmSubmit} onClose={() => !submitting && setConfirmSubmit(false)}>
        <DialogTitle>Submit "{profile.label}" for rating and feedback?</DialogTitle>
        <DialogContent>
          <DialogContentText gutterBottom>
            Once submitted, this profile is <strong>locked permanently</strong>: its text and photos
            can't be edited. You can still delete it.
          </DialogContentText>
          <DialogContentText>
            To try changes later, duplicate it into a new draft. The copy is a separate profile
            and starts its own rating from scratch.
          </DialogContentText>
          {karmaVotes > 0 && (
            <FormControlLabel
              sx={{ mt: 2 }}
              control={<Checkbox checked={useKarma} onChange={(e) => setUseKarma(e.target.checked)} />}
              label={
                `Put ${karmaVotes * karmaCost === user?.karma ? "your" : `${karmaVotes * karmaCost} of your`} ` +
                `${user?.karma} karma on it, so it gets ${karmaVotes} ${karmaVotes === 1 ? "vote" : "votes"} sooner`
              }
            />
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmSubmit(false)} disabled={submitting}>
            Keep editing
          </Button>
          <Button variant="contained" onClick={submit} disabled={submitting} data-track="profile_edit_submit_confirm">
            {submitting ? "Submitting…" : "Submit and lock"}
          </Button>
        </DialogActions>
      </Dialog>

      <Snackbar open={saved} autoHideDuration={2000} onClose={() => setSaved(false)} message="Profile saved" />
    </ProfileLayout>
  );
}

/** Allocating karma or credits from the wallet to this profile, so it gets
 *  votes, and taking back what hasn't been spent. */
function VotesPanel({ profile, onChange }: { profile: Profile; onChange: (p: Profile) => void }) {
  const { user, refreshUser } = useAuth();
  const rules = useKarmaRules();
  const [currency, setCurrency] = useState<Currency>(profile.funding ?? "karma");
  const [votes, setVotes] = useState("5");
  const [error, setError] = useState<string | null>(null);
  // The karma-test limit stopped the last allocation: credits are the way round it.
  const [limitHit, setLimitHit] = useState(false);
  const [busy, setBusy] = useState(false);
  const { hash } = useLocation();
  const ready = Boolean(rules && user);

  // Home's "Add votes" links here as #votes.
  useEffect(() => {
    if (ready && hash === "#votes") document.getElementById("votes")?.scrollIntoView({ behavior: "smooth" });
  }, [ready, hash]);

  if (!rules || !user) return null;

  const count = Number.parseInt(votes, 10);
  const valid = Number.isInteger(count) && count >= 1;
  const cost = valid ? count * voteCost(rules, currency) : 0;
  const balance = currency === "karma" ? user.karma : user.credits;
  const switching = profile.funding !== null && profile.funding !== currency;
  // Until checkout opens nobody can get credits, so offer only karma (unless
  // credits are somehow already in play here).
  const offerCredits = rules.checkout_open || user.credits > 0 || profile.funding === "credits";

  const run = async (fn: () => Promise<Profile>) => {
    setBusy(true);
    setError(null);
    setLimitHit(false);
    try {
      onChange(await fn());
      await refreshUser();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
      setLimitHit(err instanceof ApiError && err.status === 409 && currency === "karma" && profile.funding !== "karma");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Paper id="votes" sx={{ p: 3, scrollMarginTop: 16 }}>
      <Typography variant="subtitle1" fontWeight={600} gutterBottom>
        Votes
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        {profile.funding
          ? `${profile.votes_remaining} vote${profile.votes_remaining === 1 ? "" : "s"} left, paid with ${profile.funding}. ` +
            "Voters are shown it more often than profiles with nothing allocated."
          : `Nothing allocated: it only gets occasional free votes. Allocate ${offerCredits ? "karma or credits" : "karma"} to get it votes sooner.`}
      </Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "flex-start" }}>
        {offerCredits && (
          <ToggleButtonGroup
            exclusive
            size="small"
            value={currency}
            onChange={(_, value: Currency | null) => value && setCurrency(value)}
          >
            <ToggleButton value="karma" data-track="votes_currency_karma">
              Karma ({user.karma})
            </ToggleButton>
            <ToggleButton value="credits" data-track="votes_currency_credits">
              Credits ({user.credits})
            </ToggleButton>
          </ToggleButtonGroup>
        )}
        <TextField
          label="Votes"
          type="number"
          size="small"
          value={votes}
          onChange={(e) => setVotes(e.target.value)}
          inputProps={{ min: 1 }}
          sx={{ width: 110 }}
          helperText={valid ? `${cost} ${currency}` : " "}
        />
        <Button
          variant="contained"
          disabled={busy || !valid || cost > balance}
          data-track="votes_allocate"
          onClick={() => run(() => allocateVotes(profile.id, currency, count))}
        >
          Allocate
        </Button>
        {profile.funding && (
          <Button disabled={busy} data-track="votes_take_back" onClick={() => run(() => takeBackVotes(profile.id))}>
            Take back
          </Button>
        )}
      </Stack>
      <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1 }}>
        {currency === "credits" && user.credits === 0 ? (
          <>
            You have no credits.{" "}
            {rules.checkout_open && <StoreLink from="allocate_credits">Get credits</StoreLink>}
          </>
        ) : valid && cost > balance ? (
          currency === "karma" ? (
            <>
              That needs {cost} karma; you have {balance}.{" "}
              <Link component={RouterLink} to="/compare">
                Vote to earn more
              </Link>
              {rules.checkout_open && (
                <>
                  , or <StoreLink from="out_of_karma">get credits</StoreLink>
                </>
              )}
              .
            </>
          ) : (
            `That needs ${cost} credits; you have ${balance}.`
          )
        ) : switching
              ? `Switching to ${currency} returns the ${profile.funding} still allocated to your wallet.`
              : `Each vote costs ${voteCost(rules, currency)} ${currency}.` +
                (currency === "credits"
                  ? " Credit-funded profiles are shown to voters first."
                  : rules.karma_test_limit !== null
                    ? ` Karma can fund ${rules.karma_test_limit} profile${rules.karma_test_limit === 1 ? "" : "s"} at a time; credits have no limit.`
                    : "")}
      </Typography>
      {error && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {error}
          {limitHit && rules.checkout_open && (
            <>
              {" "}
              <StoreLink from="karma_test_limit">Get credits</StoreLink>
            </>
          )}
        </Alert>
      )}
    </Paper>
  );
}

function StoreLink({ from, children }: { from: StoreSource; children: ReactNode }) {
  return (
    <Link component={RouterLink} to={storeLink(from)} data-track="store_link" data-track-from={from}>
      {children}
    </Link>
  );
}

/** A submitted profile: its card can't change any more, so this
 *  is a view of how it's doing, plus the few things that can still change. */
function LockedProfile({ profile, onChange }: { profile: Profile; onChange: (p: Profile) => void }) {
  const navigate = useNavigate();
  const [label, setLabel] = useState(profile.label);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const saveLabel = () =>
    run(async () => {
      if (!label.trim()) throw new ApiError(400, "Label cannot be empty");
      onChange(await updateProfile(profile.id, { label: label.trim() }));
    });

  const duplicate = () =>
    run(async () => {
      const copy = await duplicateProfile(profile.id);
      navigate(`/profiles/${copy.id}`);
    });

  const remove = () =>
    run(async () => {
      await deleteProfile(profile.id);
      navigate("/");
    });

  return (
    <ProfileLayout profile={profile} preview={profile} previewTitle="As voters see it">
      {profile.suggest_going_public && <GoPublicPrompt profile={profile} onChange={onChange} />}

      <Paper sx={{ p: 3 }}>
        <Typography variant="subtitle1" fontWeight={600} gutterBottom>
          Rating
        </Typography>
        <RatingSummary profile={profile} />
        <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1 }}>
          {`Submitted ${new Date(profile.submitted_at!).toLocaleDateString()}. ` +
            "The range narrows as more people vote."}
        </Typography>
      </Paper>

      <ProfileFeedbackPanel profileId={profile.id} />

      <VotesPanel profile={profile} onChange={onChange} />

      <Paper sx={{ p: 3 }}>
        <Typography variant="subtitle1" fontWeight={600} gutterBottom>
          Settings
        </Typography>
        <Stack spacing={2}>
          <Stack direction="row" spacing={1} alignItems="flex-start">
            <TextField
              label="Label (private)"
              fullWidth
              size="small"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              helperText="Only you see this — used to tell variants apart"
            />
            <Button disabled={busy || label.trim() === profile.label} onClick={saveLabel}>
              Save
            </Button>
          </Stack>
          <AccountVisibilityNote />
        </Stack>
      </Paper>

      <VersionsPanel profile={profile} />

      <Paper sx={{ p: 3 }}>
        <Typography variant="subtitle1" fontWeight={600} gutterBottom>
          Want to change something?
        </Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          This profile is locked because it's been submitted for rating. Duplicate it into a new
          draft to make changes; the copy starts its own rating, so you can see which version does
          better.
        </Typography>
        <Stack direction="row" spacing={2}>
          <Button
            variant="contained"
            startIcon={<ContentCopyIcon />}
            disabled={busy}
            data-track="profile_edit_duplicate"
            onClick={duplicate}
          >
            Duplicate as new draft
          </Button>
          <Button color="error" disabled={busy} data-track="profile_edit_delete" onClick={() => setConfirmDelete(true)}>
            Delete
          </Button>
        </Stack>
      </Paper>

      {error && <Alert severity="error">{error}</Alert>}

      <Dialog open={confirmDelete} onClose={() => !busy && setConfirmDelete(false)}>
        <DialogTitle>Delete "{profile.label}"?</DialogTitle>
        <DialogContent>
          <DialogContentText gutterBottom>
            It disappears for everyone straight away: voters, the leaderboard, and you. Its rating
            is lost. This can't be undone.
          </DialogContentText>
          <DialogContentText>
            Want to fix something instead? Duplicate it first: the copy is an editable draft you can
            change and submit again. Your photos stay in your library either way.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConfirmDelete(false)} disabled={busy}>
            Cancel
          </Button>
          <Button color="error" variant="contained" onClick={remove} disabled={busy} data-track="profile_edit_delete_confirm">
            Delete
          </Button>
        </DialogActions>
      </Dialog>
    </ProfileLayout>
  );
}

function AccountVisibilityNote() {
  const { user } = useAuth();
  if (!user) return null;
  return (
    <Typography variant="body2" color="text.secondary">
      {user.is_public
        ? "Your account is public: if this profile is in the top half, it's on the leaderboard, and it's on "
        : "Your account is private: this profile is shown to people voting and giving feedback, but only you see where it ranks. "}
      {user.is_public && (
        <>
          <Link component={RouterLink} to={`/u/${user.username}`}>
            your page
          </Link>
          {". "}
        </>
      )}
      Change it on your{" "}
      <Link component={RouterLink} to="/account">
        account page
      </Link>
      .
    </Typography>
  );
}

/** Asked once, on a profile with a ready result in the top half, of an owner
 *  whose account is private and who hasn't chosen since signup. */
function GoPublicPrompt({ profile, onChange }: { profile: Profile; onChange: (p: Profile) => void }) {
  const { refreshUser } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const answer = async (isPublic: boolean) => {
    setBusy(true);
    setError(null);
    try {
      await updateAccount({ is_public: isPublic, source: "top_half_question" });
      await refreshUser();
      onChange(await getProfile(profile.id));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
      setBusy(false);
    }
  };

  return (
    <Alert severity="success">
      <Typography variant="body2" fontWeight={600}>
        This profile is in the top half.
      </Typography>
      <Typography variant="body2">
        Make your account public? It will appear on the leaderboard, and anyone will be able to see
        all your submitted profiles on your page. Ratings are shown only for profiles in the top half.
      </Typography>
      {error && (
        <Typography variant="body2" color="error">
          {error}
        </Typography>
      )}
      <Stack direction="row" spacing={1} sx={{ mt: 1.5 }}>
        <Button
          color="success"
          variant="contained"
          size="small"
          disabled={busy}
          data-track="go_public_yes"
          onClick={() => answer(true)}
        >
          Make my account public
        </Button>
        <Button color="inherit" size="small" disabled={busy} data-track="go_public_no" onClick={() => answer(false)}>
          Not now
        </Button>
      </Stack>
    </Alert>
  );
}

/** Owner only: the profile this one was duplicated from, and so on, plus
 *  everything duplicated from them, so they can see whether a change helped.
 *  Hidden until there's more than one version. */
function VersionsPanel({ profile }: { profile: Profile }) {
  const [versions, setVersions] = useState<Profile[] | null>(null);

  useEffect(() => {
    let current = true;
    listVersions(profile.id)
      .then((list) => current && setVersions(list))
      .catch(() => current && setVersions(null));
    return () => {
      current = false;
    };
  }, [profile.id]);

  if (!versions || versions.length < 2) return null;

  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="subtitle1" fontWeight={600} gutterBottom>
        Versions
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Every version of this profile, oldest first. Only you see this.
      </Typography>
      <Stack divider={<Divider flexItem />} spacing={1.5}>
        {versions.map((version, index) => {
          const isThis = version.id === profile.id;
          const rating = version.ranking
            ? `${Math.round(version.elo)} · #${version.ranking.rank} of ${version.ranking.total_profiles} · ${version.games_played} vote${version.games_played === 1 ? "" : "s"}`
            : STATUS_LABELS[version.status];
          return (
            <Stack key={version.id} direction="row" spacing={2} alignItems="center">
              <Typography variant="body2" color="text.secondary" sx={{ width: 24, flexShrink: 0 }}>
                {index + 1}
              </Typography>
              <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                {isThis ? (
                  <Typography variant="body2" fontWeight={600} noWrap>
                    {version.label}
                  </Typography>
                ) : (
                  <Link
                    component={RouterLink}
                    to={`/profiles/${version.id}`}
                    variant="body2"
                    noWrap
                    display="block"
                    data-track="profile_version_open"
                  >
                    {version.label}
                  </Link>
                )}
                <Typography variant="caption" color="text.secondary">
                  {rating}
                </Typography>
              </Box>
              {isThis && <Chip size="small" label="This version" />}
            </Stack>
          );
        })}
      </Stack>
    </Paper>
  );
}
