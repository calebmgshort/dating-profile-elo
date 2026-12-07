import ThumbUpIcon from "@mui/icons-material/ThumbUp";
import ThumbUpOutlinedIcon from "@mui/icons-material/ThumbUpOutlined";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type FormEvent, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import {
  ApiError,
  FEEDBACK_MAX_LENGTH,
  type FeedbackThread,
  deleteFeedback,
  deleteReply,
  editFeedback,
  replyToFeedback,
  setFeedbackHelpful,
} from "../api";
import ProfileCard from "./ProfileCard";
import ReportButton from "./ReportDialog";

function day(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

function Name({ username, isPublic }: { username: string | null; isPublic: boolean }) {
  if (username === null) return <>deleted user</>;
  if (!isPublic) return <>{username}</>;
  return (
    <Link component={RouterLink} to={`/u/${username}`}>
      {username}
    </Link>
  );
}

const textSx = { whiteSpace: "pre-wrap", overflowWrap: "anywhere" } as const;

/** One feedback entry and its thread, as its owner or its writer sees it
 *  (docs/design/qualitative-feedback.md, "Threads"). `onChange` gets the
 *  updated thread, or null once the writer deletes it. */
export default function FeedbackThreadView({
  thread,
  onChange,
  showCard = false,
  highlight = false,
}: {
  thread: FeedbackThread;
  onChange: (thread: FeedbackThread | null) => void;
  // On /feedback: the profile's card beside the thread.
  showCard?: boolean;
  // The thread a notification led to.
  highlight?: boolean;
}) {
  const { entry, replies, role } = thread;
  const [reply, setReply] = useState("");
  const [editing, setEditing] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const removed = entry.text === null;

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const sendReply = (event: FormEvent) => {
    event.preventDefault();
    run(async () => {
      onChange(await replyToFeedback(entry.id, reply));
      setReply("");
    });
  };

  const saveEdit = () =>
    run(async () => {
      onChange({ ...thread, entry: await editFeedback(entry.id, editing ?? "") });
      setEditing(null);
    });

  const remove = () => {
    if (!window.confirm("Delete your feedback? Its replies go too. This can't be undone.")) return;
    run(async () => {
      await deleteFeedback(entry.id);
      onChange(null);
    });
  };

  const header =
    role === "owner" ? (
      <>
        <Name username={entry.writer_username} isPublic={entry.writer_is_public} />
        {thread.profile_label && ` on "${thread.profile_label}"`}
      </>
    ) : (
      <>
        You, on <Name username={thread.owner_username} isPublic={thread.owner_is_public} />
        's profile
      </>
    );

  const body = (
    <Box sx={{ flex: 1, minWidth: 0 }}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mb: 0.5 }}>
        <Typography variant="body2" color="text.secondary">
          {header}
          {" · "}
          {day(entry.created_at)}
          {entry.edited_at && " · edited"}
        </Typography>
        {thread.unread && <Chip size="small" color="primary" label="New" />}
        {role === "writer" && entry.helpful && (
          <Chip size="small" icon={<ThumbUpIcon />} label="Marked helpful" variant="outlined" />
        )}
      </Stack>

      {removed ? (
        <Typography color="text.secondary" fontStyle="italic">
          removed
        </Typography>
      ) : editing !== null ? (
        <Stack spacing={1}>
          <TextField
            multiline
            minRows={4}
            fullWidth
            value={editing}
            onChange={(e) => setEditing(e.target.value)}
            inputProps={{ maxLength: FEEDBACK_MAX_LENGTH }}
            helperText={`${editing.length}/${FEEDBACK_MAX_LENGTH}`}
          />
          <Stack direction="row" spacing={1}>
            <Button size="small" variant="contained" disabled={busy || !editing.trim()} onClick={saveEdit}>
              Save
            </Button>
            <Button size="small" disabled={busy} onClick={() => setEditing(null)}>
              Cancel
            </Button>
          </Stack>
        </Stack>
      ) : (
        <Typography sx={textSx}>{entry.text}</Typography>
      )}

      {!removed && editing === null && (
        <Stack direction="row" spacing={1} alignItems="center" sx={{ mt: 1 }}>
          {role === "owner" ? (
            <>
              <Button
                size="small"
                variant={entry.helpful ? "contained" : "outlined"}
                startIcon={entry.helpful ? <ThumbUpIcon /> : <ThumbUpOutlinedIcon />}
                disabled={busy}
                data-track={entry.helpful ? "feedback_unhelpful" : "feedback_helpful"}
                onClick={() =>
                  run(async () => onChange({ ...thread, entry: await setFeedbackHelpful(entry.id, !entry.helpful) }))
                }
              >
                Helpful
              </Button>
              <ReportButton target={{ type: "feedback", id: entry.id, label: "this feedback" }} />
            </>
          ) : (
            <>
              <Button size="small" disabled={busy} onClick={() => setEditing(entry.text ?? "")}>
                Edit
              </Button>
              <Button size="small" color="error" disabled={busy} onClick={remove}>
                Delete
              </Button>
            </>
          )}
        </Stack>
      )}

      {replies.length > 0 && (
        <Stack spacing={1.5} sx={{ mt: 2, pl: 2, borderLeft: 3, borderColor: "divider" }}>
          {replies.map((r) => (
            <Box key={r.id}>
              <Stack direction="row" spacing={1} alignItems="center">
                <Typography variant="body2" color="text.secondary">
                  {r.mine ? "You" : <Name username={r.author_username} isPublic={r.author_is_public} />}
                  {" · "}
                  {day(r.created_at)}
                </Typography>
                {r.mine && r.text !== null && (
                  <Button
                    size="small"
                    color="inherit"
                    disabled={busy}
                    sx={{ minWidth: 0, color: "text.secondary" }}
                    onClick={() =>
                      window.confirm("Delete your reply?") &&
                      run(async () => {
                        await deleteReply(r.id);
                        onChange({ ...thread, replies: replies.filter((x) => x.id !== r.id) });
                      })
                    }
                  >
                    Delete
                  </Button>
                )}
                {!r.mine && r.text !== null && <ReportButton target={{ type: "reply", id: r.id, label: "this reply" }} />}
              </Stack>
              {r.text === null ? (
                <Typography variant="body2" color="text.secondary" fontStyle="italic">
                  removed
                </Typography>
              ) : (
                <Typography variant="body2" sx={textSx}>
                  {r.text}
                </Typography>
              )}
            </Box>
          ))}
        </Stack>
      )}

      {error && (
        <Alert severity="error" sx={{ mt: 2 }}>
          {error}
        </Alert>
      )}

      {!removed && (
        <Box component="form" onSubmit={sendReply} sx={{ mt: 2 }}>
          <Stack direction="row" spacing={1} alignItems="flex-start">
            <TextField
              size="small"
              placeholder={role === "owner" ? "Reply to them" : "Reply"}
              multiline
              maxRows={6}
              fullWidth
              value={reply}
              onChange={(e) => setReply(e.target.value)}
              inputProps={{ maxLength: FEEDBACK_MAX_LENGTH }}
            />
            <Button type="submit" variant="outlined" disabled={busy || !reply.trim()} data-track="reply_send">
              Reply
            </Button>
          </Stack>
        </Box>
      )}
    </Box>
  );

  if (!showCard) return <Box id={`thread-${entry.id}`}>{body}</Box>;
  return (
    <Paper
      id={`thread-${entry.id}`}
      sx={{ p: { xs: 2, sm: 3 }, outline: highlight ? 2 : 0, outlineColor: "primary.main" }}
    >
      <Stack direction={{ xs: "column", sm: "row" }} spacing={3}>
        <Box sx={{ width: { xs: "100%", sm: 200 }, maxWidth: 260, flexShrink: 0, alignSelf: { xs: "center", sm: "flex-start" } }}>
          <ProfileCard profile={thread.card} />
        </Box>
        {body}
      </Stack>
    </Paper>
  );
}
