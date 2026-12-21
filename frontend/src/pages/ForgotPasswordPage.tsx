import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { Link as RouterLink, useLocation } from "react-router-dom";

import { ApiError, forgotPassword } from "../api";

/** /forgot-password: email a link that sets a new password. Says the same
 *  thing whether or not the address has an account. */
export default function ForgotPasswordPage() {
  const location = useLocation();
  const [email, setEmail] = useState<string>((location.state as { email?: string } | null)?.email ?? "");
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSending(true);
    try {
      await forgotPassword(email);
      setSentTo(email.trim());
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setSending(false);
    }
  };

  return (
    <Container maxWidth="xs">
      <Box sx={{ mt: 8 }}>
        <Stack component="form" spacing={2} onSubmit={submit}>
          <Typography variant="h4" align="center">
            Reset your password
          </Typography>

          {sentTo ? (
            <>
              <Alert severity="success">
                If there's an account for {sentTo}, we've emailed it a link. It works for 1 hour. Check your spam
                folder if it doesn't arrive in a few minutes.
              </Alert>
              <Button onClick={() => setSentTo(null)} data-track="forgot_password_again">
                Use a different address, or send it again
              </Button>
            </>
          ) : (
            <>
              <Typography color="text.secondary">
                Enter the email address you signed up with, and we'll email you a link to choose a new password.
              </Typography>
              {error && <Alert severity="error">{error}</Alert>}
              <TextField
                label="Email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                autoFocus
                required
              />
              <Button type="submit" variant="contained" disabled={sending} data-track="forgot_password_submit">
                {sending ? "Sending…" : "Send the link"}
              </Button>
            </>
          )}

          <Typography variant="body2" align="center">
            Remembered it?{" "}
            <Link component={RouterLink} to="/login">
              Log in
            </Link>
          </Typography>
          <Typography variant="body2" align="center" color="text.secondary">
            No longer have that email address?{" "}
            <Link component={RouterLink} to="/contact">
              Contact us
            </Link>
          </Typography>
        </Stack>
      </Box>
    </Container>
  );
}
