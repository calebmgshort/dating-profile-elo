import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router-dom";

import { ApiError } from "../api";
import { useAuth } from "../AuthContext";

/** /reset-password?token=…: the link in the password reset email. Choosing
 *  a new password logs in here and out everywhere else. The link is only
 *  checked on submit, so a used or expired one says so then. */
export default function ResetPasswordPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { resetPassword } = useAuth();
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<string | null>(null);
  // The link itself is bad: offer a new one instead of another try.
  const [linkBroken, setLinkBroken] = useState(!token);
  const [saving, setSaving] = useState(false);

  const mismatch = repeat !== "" && repeat !== password;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== repeat) return;
    setError(null);
    setSaving(true);
    try {
      await resetPassword(token, password);
      navigate("/", { replace: true, state: { passwordReset: true } });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Something went wrong";
      setError(message);
      setLinkBroken(err instanceof ApiError && /link/i.test(message));
      setSaving(false);
    }
  };

  return (
    <Container maxWidth="xs">
      <Box sx={{ mt: 8 }}>
        <Stack component="form" spacing={2} onSubmit={submit}>
          <Typography variant="h4" align="center">
            Choose a new password
          </Typography>

          {linkBroken ? (
            <>
              <Alert severity="error">{error ?? "That link doesn't work. Send yourself a new one."}</Alert>
              <Button variant="contained" component={RouterLink} to="/forgot-password">
                Send a new link
              </Button>
            </>
          ) : (
            <>
              {error && <Alert severity="error">{error}</Alert>}
              <TextField
                label="New password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="new-password"
                helperText="At least 8 characters"
                autoFocus
                required
              />
              <TextField
                label="Repeat it"
                type="password"
                value={repeat}
                onChange={(e) => setRepeat(e.target.value)}
                autoComplete="new-password"
                error={mismatch}
                helperText={mismatch ? "The passwords don't match" : " "}
                required
              />
              <Typography variant="body2" color="text.secondary">
                You'll be logged out everywhere else.
              </Typography>
              <Button
                type="submit"
                variant="contained"
                disabled={saving || !password || password !== repeat}
                data-track="reset_password_submit"
              >
                {saving ? "Saving…" : "Set password and log in"}
              </Button>
            </>
          )}
        </Stack>
      </Box>
    </Container>
  );
}
