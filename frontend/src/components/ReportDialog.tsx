import FlagOutlinedIcon from "@mui/icons-material/FlagOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import { type FormEvent, type ReactNode, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { ApiError, type ReportTargetType, sendReport } from "../api";

const MAX_LENGTH = 2000;

export interface ReportTarget {
  type: ReportTargetType;
  id: string;
  // What the dialog calls it: "this profile", "alex_p".
  label: string;
}

/** The report form: one free-text box and nothing else. It goes to the
 *  admins and changes nothing by itself
 *  (docs/design/qualitative-feedback.md, "Reporting"). */
export function ReportDialog({
  target,
  onClose,
}: {
  target: ReportTarget | null;
  // sent: whether a report went, so the page can move on.
  onClose: (sent: boolean) => void;
}) {
  const { user } = useAuth();
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    if (sending) return;
    const wasSent = sent;
    setText("");
    setSent(false);
    setError(null);
    onClose(wasSent);
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!target) return;
    setSending(true);
    setError(null);
    try {
      await sendReport(target.type, target.id, text);
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setSending(false);
    }
  };

  let body: ReactNode;
  if (!user) {
    body = (
      <DialogContentText>
        Please{" "}
        <Link component={RouterLink} to="/login">
          log in
        </Link>{" "}
        to report someone.
      </DialogContentText>
    );
  } else if (sent) {
    body = (
      <DialogContentText>Thanks, we'll look at it.</DialogContentText>
    );
  } else {
    body = (
      <>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}
        <TextField
          label="What's wrong?"
          multiline
          minRows={3}
          fullWidth
          autoFocus
          required
          value={text}
          onChange={(e) => setText(e.target.value)}
          inputProps={{ maxLength: MAX_LENGTH }}
          helperText={`${text.length}/${MAX_LENGTH}`}
        />
      </>
    );
  }

  const canSend = Boolean(user) && !sent;
  return (
    <Dialog
      open={target !== null}
      onClose={close}
      fullWidth
      maxWidth="sm"
      PaperProps={canSend ? { component: "form", onSubmit: submit } : undefined}
    >
      <DialogTitle>Report {target?.label}</DialogTitle>
      <DialogContent>{body}</DialogContent>
      <DialogActions>
        <Button onClick={close} disabled={sending}>
          {canSend ? "Cancel" : "Close"}
        </Button>
        {canSend && (
          <Button
            type="submit"
            variant="contained"
            disabled={sending || !text.trim()}
            data-track="report_send"
            data-track-target={target?.type}
          >
            {sending ? "Sending…" : "Report"}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}

/** A flag button that reports one profile or user. */
export default function ReportButton({
  target,
  overlay = false,
  onReported,
}: {
  target: ReportTarget;
  // Drawn over a photo: white on a dark disc.
  overlay?: boolean;
  // Called once the dialog closes after a report was sent.
  onReported?: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Tooltip title="Report">
        <IconButton
          size="small"
          aria-label="Report"
          sx={
            overlay
              ? { color: "common.white", bgcolor: "rgba(0,0,0,0.35)", "&:hover": { bgcolor: "rgba(0,0,0,0.55)" } }
              : undefined
          }
          data-track="report_open"
          onClick={() => setOpen(true)}
        >
          <FlagOutlinedIcon fontSize="small" />
        </IconButton>
      </Tooltip>
      <ReportDialog
        target={open ? target : null}
        onClose={(sent) => {
          setOpen(false);
          if (sent) onReported?.();
        }}
      />
    </>
  );
}
