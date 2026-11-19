import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { ApiError, GENDER_LABELS } from "../api";

export default function AccountPage() {
  const { user } = useAuth();
  const [confirmOpen, setConfirmOpen] = useState(false);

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
            <Detail label="Gender" value={GENDER_LABELS[user.gender]} />
            <Detail
              label="Birth date"
              value={new Date(`${user.birth_date}T00:00`).toLocaleDateString()}
            />
          </Stack>
        </Paper>

        <Paper variant="outlined" sx={{ p: 3, borderColor: "error.main" }}>
          <Typography variant="subtitle1" fontWeight={600} gutterBottom>
            Delete account
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            This permanently deletes your email, password, photos, drafts, and the names, bios and
            other details on your profiles. It can't be undone.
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
