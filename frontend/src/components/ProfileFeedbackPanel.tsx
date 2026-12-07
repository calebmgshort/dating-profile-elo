import Alert from "@mui/material/Alert";
import Divider from "@mui/material/Divider";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

import { FEEDBACK_RULE, type FeedbackThread, listProfileFeedback, markNotificationsRead } from "../api";
import { useNotifications } from "../notifications";
import FeedbackThreadView from "./FeedbackThreadView";

/** The owner's view of the feedback on one submitted profile, each entry
 *  with Helpful, Report and its thread (docs/design/qualitative-feedback.md).
 *  Showing them marks their notifications read. */
export default function ProfileFeedbackPanel({ profileId }: { profileId: string }) {
  const [threads, setThreads] = useState<FeedbackThread[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { refresh } = useNotifications();

  useEffect(() => {
    let current = true;
    listProfileFeedback(profileId)
      .then((list) => {
        if (!current) return;
        setThreads(list);
        const unread = list.filter((t) => t.unread).map((t) => t.entry.id);
        if (unread.length) markNotificationsRead({ feedback_ids: unread }).then(refresh, () => {});
      })
      .catch(() => current && setError("Couldn't load the feedback"));
    return () => {
      current = false;
    };
  }, [profileId, refresh]);

  const update = (id: string, next: FeedbackThread | null) =>
    setThreads((list) => (list ?? []).flatMap((t) => (t.entry.id === id ? (next ? [next] : []) : [t])));

  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="subtitle1" fontWeight={600} gutterBottom>
        Feedback{threads && threads.length > 0 ? ` (${threads.length})` : ""}
      </Typography>
      {error && <Alert severity="error">{error}</Alert>}
      {threads?.length === 0 && (
        <Typography variant="body2" color="text.secondary">
          No feedback yet. {FEEDBACK_RULE}
        </Typography>
      )}
      {threads && threads.length > 0 && (
        <Stack spacing={3} divider={<Divider flexItem />}>
          {threads.map((thread) => (
            <FeedbackThreadView key={thread.entry.id} thread={thread} onChange={(next) => update(thread.entry.id, next)} />
          ))}
        </Stack>
      )}
    </Paper>
  );
}
