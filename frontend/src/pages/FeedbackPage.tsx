import Alert from "@mui/material/Alert";
import Badge from "@mui/material/Badge";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink, useSearchParams } from "react-router-dom";

import { FEEDBACK_RULE, type FeedbackThread, listFeedbackThreads, markNotificationsRead } from "../api";
import FeedbackThreadView from "../components/FeedbackThreadView";
import { useNotifications } from "../notifications";

type Which = "received" | "given";

/** /feedback: feedback on all your profiles (Received) and feedback you've
 *  written (Given), each with its thread, newest activity first. A
 *  notification's link (?thread=id) opens the right tab and scrolls to it. */
export default function FeedbackPage() {
  const [params, setParams] = useSearchParams();
  const target = params.get("thread");
  const [threads, setThreads] = useState<Record<Which, FeedbackThread[] | null>>({ received: null, given: null });
  const [error, setError] = useState<string | null>(null);
  const { refresh } = useNotifications();
  const tab: Which = params.get("tab") === "given" ? "given" : "received";

  useEffect(() => {
    let current = true;
    Promise.all([listFeedbackThreads("received"), listFeedbackThreads("given")])
      .then(([received, given]) => {
        if (!current) return;
        setThreads({ received, given });
        // A link to a thread opens the tab it's on.
        if (target && !params.get("tab") && given.some((t) => t.entry.id === target)) {
          setParams({ tab: "given", thread: target }, { replace: true });
        }
      })
      .catch(() => current && setError("Couldn't load your feedback"));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target]);

  const shown = threads[tab];

  // Seen on screen: mark read, then scroll to the linked thread.
  useEffect(() => {
    if (!shown) return;
    const unread = shown.filter((t) => t.unread).map((t) => t.entry.id);
    if (unread.length) markNotificationsRead({ feedback_ids: unread }).then(refresh, () => {});
    if (target) document.getElementById(`thread-${target}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [shown, target, refresh]);

  const unreadIn = (which: Which) => threads[which]?.filter((t) => t.unread).length ?? 0;

  const update = (id: string, next: FeedbackThread | null) =>
    setThreads((all) => ({
      ...all,
      [tab]: (all[tab] ?? []).flatMap((t) => (t.entry.id === id ? (next ? [{ ...next, unread: false }] : []) : [t])),
    }));

  return (
    <Box sx={{ maxWidth: 900, mx: "auto" }}>
      <Typography variant="h4" gutterBottom>
        Feedback
      </Typography>
      <Tabs
        value={tab}
        onChange={(_, value: Which) => setParams({ tab: value })}
        sx={{ mb: 3, borderBottom: 1, borderColor: "divider" }}
      >
        {(["received", "given"] as const).map((which) => (
          <Tab
            key={which}
            value={which}
            label={
              <Badge color="primary" badgeContent={unreadIn(which)} sx={{ pr: unreadIn(which) ? 1.5 : 0 }}>
                {which === "received" ? "Received" : "Given"}
              </Badge>
            }
          />
        ))}
      </Tabs>

      {error && <Alert severity="error">{error}</Alert>}
      {!shown && !error && (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress />
        </Box>
      )}
      {shown?.length === 0 &&
        (tab === "received" ? (
          <Stack spacing={1}>
            <Typography color="text.secondary">No feedback on your profiles yet.</Typography>
            <Typography variant="body2" color="text.secondary">
              {FEEDBACK_RULE}
            </Typography>
            <Box>
              <Button component={RouterLink} to="/give-feedback" variant="outlined" sx={{ mt: 1 }}>
                Give feedback
              </Button>
            </Box>
          </Stack>
        ) : (
          <Stack spacing={1}>
            <Typography color="text.secondary">You haven't given any feedback yet.</Typography>
            <Box>
              <Button component={RouterLink} to="/give-feedback" variant="outlined" sx={{ mt: 1 }}>
                Give feedback
              </Button>
            </Box>
          </Stack>
        ))}
      <Stack spacing={3}>
        {shown?.map((thread) => (
          <FeedbackThreadView
            key={thread.entry.id}
            thread={thread}
            showCard
            highlight={thread.entry.id === target}
            onChange={(next) => update(thread.entry.id, next)}
          />
        ))}
      </Stack>
    </Box>
  );
}
