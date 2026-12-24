import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useEffect, useState } from "react";
import { Link as RouterLink, useLocation, useNavigate } from "react-router-dom";

import { hasDetails, useAboutYou } from "../aboutYou";
import { useAuth } from "../AuthContext";
import { ApiError, GENDER_LABELS, updateAccount } from "../api";

// Gender and birth date are asked after signup, so they may not be in yet.
const NOT_GIVEN = "Not given yet";

export default function AccountPage() {
  const { user } = useAuth();
  const { askAboutYou } = useAboutYou();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const { hash } = useLocation();

  // "Manage your emails" at the foot of every email links here as #emails.
  useEffect(() => {
    if (user && hash === "#emails") document.getElementById("emails")?.scrollIntoView({ behavior: "smooth" });
  }, [user, hash]);

  if (!user) return null;

  return (
    <Box sx={{ maxWidth: 600, mx: "auto" }}>
      <Typography variant="h5" fontWeight={700} sx={{ mb: 3 }}>
        Account
      </Typography>
      <Stack spacing={3}>
        <Paper sx={{ p: 3 }}>
          <Stack spacing={1}>
            <Detail label="Email" value={user.email} />
            <Detail label="Gender" value={user.gender ? GENDER_LABELS[user.gender] : NOT_GIVEN} />
            <Detail
              label="Birth date"
              value={user.birth_date ? new Date(`${user.birth_date}T00:00`).toLocaleDateString() : NOT_GIVEN}
            />
            {!hasDetails(user) && (
              <Box sx={{ pt: 1 }}>
                <Button size="small" variant="outlined" data-track="account_about_you" onClick={() => askAboutYou("account")}>
                  Tell us about you
                </Button>
              </Box>
            )}
          </Stack>
        </Paper>

        <Paper sx={{ p: 3 }}>
          <Stack spacing={3}>
            <UsernameSetting />
            <VisibilitySetting />
            <EmailNotificationsSetting />
          </Stack>
        </Paper>

        <Paper sx={{ p: 3 }}>
          <ChangePasswordSetting />
        </Paper>


        <Paper variant="outlined" sx={{ p: 3, borderColor: "error.main" }}>
          <Typography variant="subtitle1" fontWeight={600} gutterBottom>
            Delete account
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            This permanently deletes your email, password, photos, drafts, the names, bios and other
            details on your profiles, and the feedback you've written and received. It can't be
            undone.
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            Your votes stay, because other profiles' ratings depend on them. So do your gender,
            birth month and year, and each rated profile's gender, age, height and rating, so the
            votes can still be analysed by who voted on whom. None of it is shown to anyone.
          </Typography>
          <Button color="error" variant="contained" data-track="account_delete" onClick={() => setConfirmOpen(true)}>
            Delete account
          </Button>
        </Paper>
      </Stack>

      <DeleteAccountDialog open={confirmOpen} onClose={() => setConfirmOpen(false)} />
    </Box>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <Stack direction="row" spacing={2}>
      <Typography variant="body2" color="text.secondary" sx={{ width: 100, flexShrink: 0 }}>
        {label}
      </Typography>
      <Typography variant="body2" sx={{ wordBreak: "break-all" }}>
        {value}
      </Typography>
    </Stack>
  );
}

function UsernameSetting() {
  const { user, refreshUser } = useAuth();
  const [editing, setEditing] = useState(false);
  const [username, setUsername] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (!user) return null;

  const start = () => {
    setUsername(user.username);
    setError(null);
    setEditing(true);
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      await updateAccount({ username });
      await refreshUser();
      setEditing(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change your username");
    } finally {
      setSaving(false);
    }
  };

  if (!editing) {
    return (
      <Stack direction="row" spacing={2} alignItems="center">
        <Typography variant="body2" color="text.secondary" sx={{ width: 100, flexShrink: 0 }}>
          Username
        </Typography>
        <Typography variant="body2" sx={{ flexGrow: 1, wordBreak: "break-all" }}>
          {user.username}
        </Typography>
        <Button size="small" onClick={start} data-track="account_username_edit">
          Change
        </Button>
      </Stack>
    );
  }

  return (
    <Stack component="form" spacing={2} onSubmit={save}>
      {error && <Alert severity="error">{error}</Alert>}
      <TextField
        label="Username"
        value={username}
        onChange={(e) => setUsername(e.target.value)}
        inputProps={{ maxLength: 20 }}
        helperText="3–20 letters, numbers or underscores. Your old name is kept for you for 30 days, so nobody else can take it straight away."
        autoFocus
        required
      />
      <Stack direction="row" spacing={1}>
        <Button type="submit" variant="contained" disabled={saving} data-track="account_username_save">
          {saving ? "Saving…" : "Save"}
        </Button>
        <Button onClick={() => setEditing(false)} disabled={saving}>
          Cancel
        </Button>
      </Stack>
    </Stack>
  );
}

function VisibilitySetting() {
  const { user, refreshUser } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (!user) return null;

  const toggle = async (on: boolean) => {
    setError(null);
    setSaving(true);
    try {
      await updateAccount({ is_public: on });
      await refreshUser();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change the setting");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Stack spacing={1}>
      {error && <Alert severity="error">{error}</Alert>}
      <FormControlLabel
        control={
          <Switch
            checked={user.is_public}
            disabled={saving}
            onChange={(e) => toggle(e.target.checked)}
            data-track="account_visibility"
          />
        }
        label={user.is_public ? "Public account" : "Private account"}
      />
      <Typography variant="caption" color="text.secondary">
        {user.is_public ? (
          <>
            Your profiles in the top half appear on the leaderboard, and anyone can see all your
            submitted profiles on{" "}
            <Link component={RouterLink} to={`/u/${user.username}`}>
              your page
            </Link>
            . Ratings are shown only for profiles in the top half.
          </>
        ) : (
          "Your profiles are still shown to people voting and giving feedback (who see your username), " +
          "but nobody else sees them or where they rank. Make your account public to appear on the " +
          "leaderboard and get a page of your own."
        )}
      </Typography>
    </Stack>
  );
}

function EmailNotificationsSetting() {
  const { user, refreshUser } = useAuth();
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  if (!user) return null;

  const toggle = async (on: boolean) => {
    setError(null);
    setSaving(true);
    try {
      await updateAccount({ email_notifications: on });
      await refreshUser();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change the setting");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Stack id="emails" spacing={1} sx={{ scrollMarginTop: 16 }}>
      {error && <Alert severity="error">{error}</Alert>}
      <FormControlLabel
        control={
          <Switch
            checked={user.email_notifications}
            disabled={saving}
            onChange={(e) => toggle(e.target.checked)}
            data-track="account_email_notifications"
          />
        }
        label="Email me when I get feedback or replies"
      />
      <Typography variant="body2" color="text.secondary">
        Emails about your account itself, like confirming your address, a password change or a message from the
        moderators, are always sent.
      </Typography>
    </Stack>
  );
}

function ChangePasswordSetting() {
  const { changePassword } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [saving, setSaving] = useState(false);

  const mismatch = repeat !== "" && repeat !== next;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (next !== repeat) return;
    setError(null);
    setDone(false);
    setSaving(true);
    try {
      await changePassword(current, next);
      setCurrent("");
      setNext("");
      setRepeat("");
      setDone(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change your password");
    } finally {
      setSaving(false);
    }
  };

  return (
    <Stack component="form" spacing={2} onSubmit={submit}>
      <Box>
        <Typography variant="subtitle1" fontWeight={600}>
          Password
        </Typography>
        <Typography variant="body2" color="text.secondary">
          Changing it logs you out everywhere else.
        </Typography>
      </Box>
      {error && <Alert severity="error">{error}</Alert>}
      {done && (
        <Alert severity="success" onClose={() => setDone(false)}>
          Password changed. You've been logged out everywhere else.
        </Alert>
      )}
      <TextField
        label="Current password"
        type="password"
        size="small"
        autoComplete="current-password"
        value={current}
        onChange={(e) => setCurrent(e.target.value)}
        helperText={
          <>
            Forgot it?{" "}
            <Link component={RouterLink} to="/forgot-password">
              Reset it by email
            </Link>
          </>
        }
        required
      />
      <TextField
        label="New password"
        type="password"
        size="small"
        autoComplete="new-password"
        value={next}
        onChange={(e) => setNext(e.target.value)}
        helperText="At least 8 characters"
        required
      />
      <TextField
        label="Repeat new password"
        type="password"
        size="small"
        autoComplete="new-password"
        value={repeat}
        onChange={(e) => setRepeat(e.target.value)}
        error={mismatch}
        helperText={mismatch ? "The passwords don't match" : undefined}
        required
      />
      <Box>
        <Button
          type="submit"
          variant="contained"
          disabled={saving || !current || !next || next !== repeat}
          data-track="account_change_password"
        >
          {saving ? "Saving…" : "Change password"}
        </Button>
      </Box>
    </Stack>
  );
}

function DeleteAccountDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { deleteAccount } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);

  const close = () => {
    if (deleting) return;
    setPassword("");
    setError(null);
    onClose();
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setDeleting(true);
    setError(null);
    try {
      await deleteAccount(password);
      navigate("/welcome", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not delete your account");
      setDeleting(false);
    }
  };

  return (
    <Dialog open={open} onClose={close} PaperProps={{ component: "form", onSubmit: submit }}>
      <DialogTitle>Delete your account?</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 2 }}>
          This is permanent. Enter your password to confirm.
        </DialogContentText>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}
        <TextField
          label="Password"
          type="password"
          fullWidth
          autoFocus
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </DialogContent>
      <DialogActions>
        <Button onClick={close} disabled={deleting}>
          Cancel
        </Button>
        <Button
          type="submit"
          color="error"
          variant="contained"
          disabled={deleting || !password}
          data-track="account_delete_confirm"
        >
          {deleting ? "Deleting…" : "Delete account"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
