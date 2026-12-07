import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { type AdminReport, ApiError, type ReportAction, listReports, liftSuspension, resolveReport } from "../api";
import ProfileCard from "../components/ProfileCard";

const TARGET_LABELS = { profile: "Profile", user: "Username", feedback: "Feedback", reply: "Reply" } as const;

const ACTION_LABELS: Record<ReportAction, string> = {
  dismiss: "Dismissed",
  warn: "Warned",
  suspend: "Account suspended",
};

const MAX_MESSAGE = 2000;

// What each action's dialog says. Warning and suspending need a message;
// dismissing doesn't.
const DIALOGS: Record<ReportAction, { title: string; explain: string; label: string; button: string }> = {
  suspend: {
    title: "Suspend this account",
    explain:
      "They can't log in, and nothing they submitted is shown, until you lift it. They're emailed that they were suspended, with your message.",
    label: "Message to them",
    button: "Suspend",
  },
  warn: {
    title: "Warn this account",
    explain:
      "Nothing changes on their account. They're emailed a warning with your message, and whoever reported it is told they were warned (without your message).",
    label: "Message to them",
    button: "Warn",
  },
  dismiss: {
    title: "Dismiss this report",
    explain:
      "Nothing changes for the reported account. Whoever reported it is emailed that you looked and took no action, with your message if you write one.",
    label: "Message to the reporter (optional)",
    button: "Dismiss",
  },
};

function when(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

/** The Admin page's Reports tab (/admin/reports): every report
 *  (docs/design/qualitative-feedback.md, "Moderation"). */
export default function AdminReportsPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState<"open" | "resolved">("open");
  const [reports, setReports] = useState<AdminReport[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = (status: "open" | "resolved") => {
    setReports(null);
    setError(null);
    listReports(status)
      .then(setReports)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load reports"));
  };

  useEffect(() => load(tab), [tab]);

  if (!user?.is_admin) return null;

  return (
    <Box sx={{ maxWidth: 900 }}>
      <Tabs value={tab} onChange={(_, value) => setTab(value)} sx={{ mb: 3 }}>
        <Tab value="open" label="Open" />
        <Tab value="resolved" label="Resolved" />
      </Tabs>

      {error && <Alert severity="error">{error}</Alert>}
      {reports === null && !error && (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress />
        </Box>
      )}
      {reports?.length === 0 && (
        <Typography color="text.secondary">{tab === "open" ? "No open reports." : "Nothing resolved yet."}</Typography>
      )}
      <Stack spacing={3}>
        {reports?.map((report) => (
          <ReportItem key={report.id} report={report} onChanged={() => load(tab)} />
        ))}
      </Stack>
    </Box>
  );
}

function ResolveDialog({
  action,
  onClose,
  onSubmit,
}: {
  action: ReportAction | null;
  onClose: () => void;
  onSubmit: (action: ReportAction, message: string) => Promise<void>;
}) {
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const dialog = action ? DIALOGS[action] : null;
  const needsMessage = action === "warn" || action === "suspend";

  const close = () => {
    if (sending) return;
    setMessage("");
    setError(null);
    onClose();
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!action) return;
    setSending(true);
    setError(null);
    try {
      await onSubmit(action, message);
      setMessage("");
      onClose();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog
      open={action !== null}
      onClose={close}
      fullWidth
      maxWidth="sm"
      PaperProps={{ component: "form", onSubmit: submit }}
    >
      <DialogTitle>{dialog?.title}</DialogTitle>
      <DialogContent>
        <DialogContentText sx={{ mb: 2 }}>{dialog?.explain}</DialogContentText>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}
        <TextField
          label={dialog?.label}
          multiline
          minRows={4}
          fullWidth
          autoFocus
          required={needsMessage}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          inputProps={{ maxLength: MAX_MESSAGE }}
          helperText={`${message.length}/${MAX_MESSAGE}`}
        />
      </DialogContent>
      <DialogActions>
        <Button onClick={close} disabled={sending}>
          Cancel
        </Button>
        <Button
          type="submit"
          variant="contained"
          color={action === "suspend" ? "error" : action === "warn" ? "warning" : "primary"}
          disabled={sending || (needsMessage && !message.trim())}
        >
          {sending ? "Sending…" : dialog?.button}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function ReportItem({ report, onChanged }: { report: AdminReport; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resolving, setResolving] = useState<ReportAction | null>(null);

  const lift = async () => {
    setBusy(true);
    setError(null);
    try {
      await liftSuspension(report.id);
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
      setBusy(false);
    }
  };

  const owner = report.target_username ?? "a deleted account";

  return (
    <Paper sx={{ p: 3 }}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mb: 1 }}>
        <Chip size="small" label={TARGET_LABELS[report.target_type]} />
        {report.target_user_suspended && <Chip size="small" color="error" label="Suspended" />}
        {report.target_user_warnings > 0 && (
          <Chip
            size="small"
            color="warning"
            label={`Warned ${report.target_user_warnings} time${report.target_user_warnings === 1 ? "" : "s"}`}
          />
        )}
        {report.open_reports_on_target > 1 && (
          <Chip size="small" color="info" label={`${report.open_reports_on_target} open reports on this`} />
        )}
        <Typography variant="body2" color="text.secondary">
          {{ user: "Username of ", profile: "By ", feedback: "Written by ", reply: "Written by " }[report.target_type]}
          {report.target_username ? (
            <Link component={RouterLink} to={`/u/${report.target_username}`}>
              {owner}
            </Link>
          ) : (
            owner
          )}
          {" · reported by "}
          {report.reporter_username ?? "a deleted account"}
          {" · "}
          {when(report.created_at)}
        </Typography>
      </Stack>

      <Typography sx={{ whiteSpace: "pre-wrap", borderLeft: 3, borderColor: "divider", pl: 2, my: 2 }}>
        {report.text}
      </Typography>

      {(report.target_type === "feedback" || report.target_type === "reply") && (
        <Box sx={{ mb: 2 }}>
          <Typography variant="body2" color="text.secondary" gutterBottom>
            {report.target_type === "feedback" ? "The feedback:" : "The reply, in a feedback thread:"}
          </Typography>
          <Typography sx={{ whiteSpace: "pre-wrap", bgcolor: "action.hover", p: 2, borderRadius: 1 }}>
            {report.feedback_text ?? "(removed)"}
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 2 }}>
            {report.target_type === "feedback" ? "On this profile (the reporter's):" : "About this profile:"}
          </Typography>
        </Box>
      )}
      {report.card && (
        <Box sx={{ maxWidth: 320, mb: 2 }}>
          <ProfileCard profile={report.card} />
        </Box>
      )}
      {report.target_type === "user" && (
        <Typography variant="h6" sx={{ mb: 2 }}>
          {owner}
        </Typography>
      )}

      {report.status !== "open" && report.action && (
        <Box sx={{ mb: 1 }}>
          <Typography variant="body2" color="text.secondary">
            {ACTION_LABELS[report.action]} by {report.resolved_by_username ?? "a deleted account"}
            {report.resolved_at && ` · ${when(report.resolved_at)}`}
          </Typography>
          {report.resolution_note && (
            <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", mt: 0.5 }}>
              Message: {report.resolution_note}
            </Typography>
          )}
        </Box>
      )}
      {error && (
        <Alert severity="error" sx={{ mb: 1 }}>
          {error}
        </Alert>
      )}

      <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
        {report.status === "open" && (
          <Button size="small" variant="outlined" disabled={busy} onClick={() => setResolving("dismiss")}>
            Dismiss
          </Button>
        )}
        {report.status === "open" && (
          <Button
            size="small"
            variant="outlined"
            color="warning"
            disabled={busy || !report.target_username}
            onClick={() => setResolving("warn")}
          >
            Warn & resolve
          </Button>
        )}
        {report.target_user_suspended ? (
          <Button size="small" disabled={busy} onClick={lift}>
            Lift suspension
          </Button>
        ) : (
          <Button
            size="small"
            variant="contained"
            color="error"
            disabled={busy || !report.target_username}
            onClick={() => setResolving("suspend")}
          >
            Suspend user
          </Button>
        )}
      </Stack>

      <ResolveDialog
        action={resolving}
        onClose={() => setResolving(null)}
        onSubmit={async (action, message) => {
          await resolveReport(report.id, action, message);
          onChanged();
        }}
      />
    </Paper>
  );
}
