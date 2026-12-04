import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { ApiError, sendContactMessage } from "../api";

const MIN_LENGTH = 10;
const MAX_LENGTH = 5000;

export default function ContactPage() {
  const { user } = useAuth();
  const [searchParams] = useSearchParams();
  const [message, setMessage] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [website, setWebsite] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);

  const length = message.trim().length;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await sendContactMessage({
        message,
        contact_email: user ? undefined : contactEmail || undefined,
        page: searchParams.get("from") ?? undefined,
        website: website || undefined,
      });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send your message");
    } finally {
      setSubmitting(false);
    }
  };

  const reset = () => {
    setMessage("");
    setSent(false);
  };

  return (
    <Box sx={{ maxWidth: 600, mx: "auto" }}>
      <Typography variant="h5" fontWeight={700} gutterBottom>
        Contact
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
        Found a bug, or have an idea to make this better? I read every message.
      </Typography>

      {sent ? (
        <Paper sx={{ p: 3 }}>
          <Typography variant="subtitle1" fontWeight={600} gutterBottom>
            Thanks, got it!
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            {user || contactEmail
              ? "If I have a question I'll reply by email."
              : "You didn't leave an email, so I won't be able to reply, but I'll still read it."}
          </Typography>
          <Button onClick={reset}>Send another message</Button>
        </Paper>
      ) : (
        <Paper component="form" onSubmit={submit} sx={{ p: 3 }}>
          <Stack spacing={2}>
            {error && <Alert severity="error">{error}</Alert>}
            <TextField
              label="Your message"
              multiline
              minRows={5}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              error={length > MAX_LENGTH}
              helperText={`${length} / ${MAX_LENGTH}`}
              FormHelperTextProps={{ sx: { textAlign: "right" } }}
              required
            />
            {!user && (
              <TextField
                label="Your email (optional)"
                type="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
                autoComplete="email"
                helperText="Only if you'd like a reply."
              />
            )}
            {/* Hidden from people; bots that fill in every field give themselves away. */}
            <Box aria-hidden sx={{ position: "absolute", left: -10000, width: 1, height: 1, overflow: "hidden" }}>
              <input
                name="website"
                tabIndex={-1}
                autoComplete="off"
                value={website}
                onChange={(e) => setWebsite(e.target.value)}
              />
            </Box>
            <Box>
              <Button
                type="submit"
                variant="contained"
                disabled={submitting || length < MIN_LENGTH || length > MAX_LENGTH}
                data-track="contact_send"
              >
                {submitting ? "Sending…" : "Send"}
              </Button>
            </Box>
          </Stack>
        </Paper>
      )}
    </Box>
  );
}
