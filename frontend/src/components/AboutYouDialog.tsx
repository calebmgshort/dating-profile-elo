import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import ToggleButton from "@mui/material/ToggleButton";
import ToggleButtonGroup from "@mui/material/ToggleButtonGroup";
import Typography from "@mui/material/Typography";
import { type FormEvent, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { MINIMUM_AGE, ageOn } from "../age";
import { type AboutYouWhere, ApiError, GENDER_LABELS, type Gender, updateAccount } from "../api";
import { announceHeldVotes } from "../heldVotes";

/** "Tell us about you": gender and birth date, asked the first time they're
 *  needed rather than at signup (docs/design/lighter-signup.md). Also offers
 *  to change the username made up at signup. Opened through aboutYou.tsx. */
export default function AboutYouDialog(props: {
  open: boolean;
  where: AboutYouWhere;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const { user, refreshUser } = useAuth();
  const [gender, setGender] = useState<Gender | null>(null);
  const [birthDate, setBirthDate] = useState("");
  const [username, setUsername] = useState("");
  const [error, setError] = useState<string | null>(null);
  // Turned away for being under 18: point them at deleting the account.
  const [tooYoung, setTooYoung] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!props.open || !user) return;
    setGender(user.gender);
    setBirthDate(user.birth_date ?? "");
    setUsername(user.username);
    setError(null);
    setTooYoung(false);
  }, [props.open, user]);

  if (!user) return null;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setTooYoung(false);
    if (!gender) {
      setError("Please choose a gender");
      return;
    }
    if (!birthDate) {
      setError("Please enter your birth date");
      return;
    }
    if (ageOn(birthDate, new Date()) < MINIMUM_AGE) {
      setTooYoung(true);
      return;
    }
    setSaving(true);
    try {
      const saved = await updateAccount({
        gender,
        birth_date: birthDate,
        ...(username.trim() !== user.username ? { username: username.trim() } : {}),
        about_you_where: props.where,
      });
      // Gender and birth date may have been all that held their votes back.
      announceHeldVotes(saved);
      await refreshUser();
      props.onSaved();
    } catch (err) {
      if (err instanceof ApiError && err.status === 403) setTooYoung(true);
      else setError(err instanceof ApiError ? err.message : "Could not save");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={props.open} onClose={props.onCancel} maxWidth="xs" fullWidth>
      <form onSubmit={save} noValidate>
        <DialogTitle>Tell us about you</DialogTitle>
        <DialogContent>
          <Stack spacing={2.5} sx={{ pt: 0.5 }}>
            <Typography variant="body2" color="text.secondary">
              We use these to show how different people vote. Nobody sees your birth date; profiles show your age.
            </Typography>
            {error && <Alert severity="error">{error}</Alert>}
            {tooYoung && (
              <Alert severity="error">
                You must be at least {MINIMUM_AGE} to use Profile Lab. You can delete your account on your{" "}
                <Link component={RouterLink} to="/account" onClick={props.onCancel}>
                  Account page
                </Link>
                .
              </Alert>
            )}
            <Stack spacing={1}>
              <Typography variant="body2" fontWeight={500}>
                Gender
              </Typography>
              <ToggleButtonGroup
                exclusive
                fullWidth
                size="small"
                color="primary"
                value={gender}
                onChange={(_, value: Gender | null) => value && setGender(value)}
                disabled={user.gender !== null}
                aria-label="Gender"
              >
                {(Object.keys(GENDER_LABELS) as Gender[]).map((g) => (
                  <ToggleButton key={g} value={g} data-track={`about_you_gender_${g}`}>
                    {GENDER_LABELS[g]}
                  </ToggleButton>
                ))}
              </ToggleButtonGroup>
            </Stack>
            <TextField
              label="Birth date"
              type="date"
              value={birthDate}
              onChange={(e) => setBirthDate(e.target.value)}
              disabled={user.birth_date !== null}
              autoComplete="bday"
              InputLabelProps={{ shrink: true }}
              required
            />
            <TextField
              label="Username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              inputProps={{ maxLength: 20 }}
              helperText="Keep this one or pick your own. It's shown with your profiles and feedback."
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={props.onCancel} color="inherit">
            Not now
          </Button>
          <Button type="submit" variant="contained" disabled={saving} data-track="about_you_save">
            Save
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
