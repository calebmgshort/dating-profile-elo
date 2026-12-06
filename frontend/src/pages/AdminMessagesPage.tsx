import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

import { type AdminMessage, ApiError, listAdminMessages } from "../api";

/** The Admin page's Messages tab (/admin/messages): the latest Contact page
 *  messages, which are also emailed to CONTACT_EMAIL_TO. */
export default function AdminMessagesPage() {
  const [messages, setMessages] = useState<AdminMessage[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listAdminMessages()
      .then(setMessages)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load messages"));
  }, []);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!messages)
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  if (messages.length === 0) return <Typography color="text.secondary">No messages yet.</Typography>;

  return (
    <Stack spacing={2} sx={{ maxWidth: 900 }}>
      <Typography variant="body2" color="text.secondary">
        The latest {messages.length} messages from the Contact page, newest first.
      </Typography>
      {messages.map((m) => (
        <Paper key={m.id} sx={{ p: { xs: 2, sm: 3 } }}>
          <Typography variant="body2" color="text.secondary" gutterBottom>
            {m.sender_username ?? "Logged out"}
            {m.reply_to && (
              <>
                {" · "}
                <Link href={`mailto:${m.reply_to}`}>{m.reply_to}</Link>
              </>
            )}
            {" · "}
            {new Date(m.created_at).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
            {m.page && ` · from ${m.page}`}
          </Typography>
          <Typography sx={{ whiteSpace: "pre-wrap" }}>{m.message}</Typography>
          {m.user_agent && (
            <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1 }}>
              {m.user_agent}
            </Typography>
          )}
        </Paper>
      ))}
    </Stack>
  );
}
