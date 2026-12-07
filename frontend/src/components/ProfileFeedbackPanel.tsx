import ThumbUpIcon from "@mui/icons-material/ThumbUp";
import ThumbUpOutlinedIcon from "@mui/icons-material/ThumbUpOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Divider from "@mui/material/Divider";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { ApiError, FEEDBACK_RULE, type FeedbackEntry, listProfileFeedback, setFeedbackHelpful } from "../api";
import ReportButton from "./ReportDialog";

function day(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { dateStyle: "medium" });
}

function Writer({ entry }: { entry: FeedbackEntry }) {
  if (entry.writer_username === null) return <>deleted user</>;
  if (!entry.writer_is_public) return <>{entry.writer_username}</>;
  return (
    <Link component={RouterLink} to={`/u/${entry.writer_username}`}>
      {entry.writer_username}
    </Link>
  );
}

/** The owner's view of the feedback on one submitted profile, with Helpful
 *  and Report on each entry (docs/design/qualitative-feedback.md). */
export default function ProfileFeedbackPanel({ profileId }: { profileId: string }) {
  const [entries, setEntries] = useState<FeedbackEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    listProfileFeedback(profileId)
      .then((list) => current && setEntries(list))
      .catch(() => current && setError("Couldn't load the feedback"));
    return () => {
      current = false;
    };
  }, [profileId]);

  const toggleHelpful = async (entry: FeedbackEntry) => {
    setError(null);
    try {
      const updated = await setFeedbackHelpful(entry.id, !entry.helpful);
      setEntries((list) => list?.map((e) => (e.id === updated.id ? updated : e)) ?? null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    }
  };

  return (
    <Paper sx={{ p: 3 }}>
      <Typography variant="subtitle1" fontWeight={600} gutterBottom>
        Feedback{entries && entries.length > 0 ? ` (${entries.length})` : ""}
      </Typography>
      {error && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {error}
        </Alert>
      )}
      {entries?.length === 0 && (
        <Typography variant="body2" color="text.secondary">
          No feedback yet. {FEEDBACK_RULE}
        </Typography>
      )}
      {entries && entries.length > 0 && (
        <Stack spacing={2} divider={<Divider flexItem />}>
          {entries.map((entry) => (
            <div key={entry.id}>
                <Typography variant="body2" color="text.secondary" gutterBottom>
                  <Writer entry={entry} />
                  {" · "}
                  {day(entry.created_at)}
                  {entry.edited_at && " · edited"}
                </Typography>
                {entry.text === null ? (
                  <Typography color="text.secondary" fontStyle="italic">
                    removed
                  </Typography>
                ) : (
                  <>
                    <Typography sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{entry.text}</Typography>
                    <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1 }}>
                      <Button
                        size="small"
                        variant={entry.helpful ? "contained" : "outlined"}
                        startIcon={entry.helpful ? <ThumbUpIcon /> : <ThumbUpOutlinedIcon />}
                        data-track={entry.helpful ? "feedback_unhelpful" : "feedback_helpful"}
                        onClick={() => toggleHelpful(entry)}
                      >
                        Helpful
                      </Button>
                      <ReportButton target={{ type: "feedback", id: entry.id, label: "this feedback" }} />
                    </Stack>
                  </>
                )}
            </div>
          ))}
        </Stack>
      )}
    </Paper>
  );
}
