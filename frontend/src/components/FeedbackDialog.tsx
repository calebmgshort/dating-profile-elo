import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import TextField from "@mui/material/TextField";
import { type FormEvent, useEffect, useState } from "react";

import { ApiError, FEEDBACK_MAX_LENGTH, type FeedbackEntry, editFeedback, giveFeedback } from "../api";

export const FEEDBACK_PLACEHOLDER =
  "Which photo works best, and which would you drop? What would you change in the bio? What's your first impression?";

/** The feedback form in a dialog, for the voting page
 *  (docs/design/qualitative-feedback.md, "Feedback from the voting page").
 *  Gives new feedback, or edits `existing`. Never shows whose profile it is,
 *  so voting stays about the card. */
export default function FeedbackDialog({
  profileId,
  existing,
  draft = "",
  onClose,
}: {
  // The profile to write about, or null when closed.
  profileId: string | null;
  existing: FeedbackEntry | null;
  // Text to start new feedback with (feedback just taken back).
  draft?: string;
  // saved: the entry as it now is, if it was sent or edited.
  onClose: (saved: FeedbackEntry | null) => void;
}) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (profileId !== null) {
      setText(existing?.text ?? draft);
      setError(null);
    }
  }, [profileId, existing, draft]);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (profileId === null) return;
    setSending(true);
    setError(null);
    try {
      const saved = existing ? await editFeedback(existing.id, text) : await giveFeedback(profileId, text, "compare");
      onClose(saved);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't send your feedback");
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog
      open={profileId !== null}
      onClose={() => !sending && onClose(null)}
      fullWidth
      maxWidth="sm"
      PaperProps={{ component: "form", onSubmit: submit }}
    >
      <DialogTitle>{existing ? "Edit your feedback" : "Give feedback"}</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 2 }}>
          Only the profile's owner will read it. You'll find it, and any replies, on your Feedback page.
        </DialogContentText>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}
        <TextField
          label="Your feedback"
          placeholder={FEEDBACK_PLACEHOLDER}
          InputLabelProps={{ shrink: true }}
          multiline
          minRows={6}
          fullWidth
          autoFocus
          value={text}
          onChange={(e) => setText(e.target.value)}
          inputProps={{ maxLength: FEEDBACK_MAX_LENGTH }}
          helperText={`${text.length}/${FEEDBACK_MAX_LENGTH}`}
        />
      </DialogContent>
      <DialogActions>
        <Button onClick={() => onClose(null)} disabled={sending}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant="contained"
          disabled={sending || !text.trim() || text.trim() === existing?.text}
          data-track={existing ? "compare_feedback_edit" : "compare_feedback_send"}
        >
          {sending ? "Sending…" : existing ? "Save" : "Send"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
