import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import CircularProgress from "@mui/material/CircularProgress";
import Grid from "@mui/material/Grid";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import { useAuth } from "../AuthContext";
import {
  ApiError,
  type ProfileCardData,
  type UserPage as UserPageData,
  getUserPage,
} from "../api";
import ProfilePreviewDialog from "../components/ProfilePreviewDialog";
import ProfileTile from "../components/ProfileTile";
import ReportButton from "../components/ReportDialog";

/** A public account's page: every submitted profile, with ratings only for
 *  those in the top half (the rest show their card alone). */
export default function UserPage() {
  const { username = "" } = useParams();
  const { user } = useAuth();
  const [page, setPage] = useState<UserPageData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState<ProfileCardData | null>(null);

  useEffect(() => {
    setPage(null);
    setError(null);
    getUserPage(username)
      .then(setPage)
      .catch((err) =>
        setError(
          err instanceof ApiError && err.status === 404
            ? "There's no public account with that username."
            : "Failed to load this page",
        ),
      );
  }, [username, user]);

  if (error) return <Alert severity="info">{error}</Alert>;
  if (page === null) {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }

  const isMe = user?.id === page.id;

  const joined = new Date(`${page.joined}T00:00`).toLocaleDateString(undefined, { month: "long", year: "numeric" });

  return (
    <Box>
      <Stack direction="row" alignItems="center" spacing={1}>
        <Typography variant="h4">{page.username}</Typography>
        {!isMe && <ReportButton target={{ type: "user", id: page.id, label: page.username }} />}
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
        Joined {joined}
        {page.feedback_written > 0 &&
          ` · ${page.feedback_written} feedback written, ${page.feedback_helpful} marked helpful`}
      </Typography>
      {page.profiles.length === 0 ? (
        <Typography>No profiles submitted for rating yet.</Typography>
      ) : (
        <Grid container spacing={2}>
          {page.profiles.map(({ card, leaderboard }) => (
            <Grid key={card.id} item xs={12} sm={6} md={4} lg={3}>
              <ProfileTile
                card={card}
                rated={leaderboard}
                onPreview={() => setPreviewing(card)}
                trackAs="user_page_preview"
              />
            </Grid>
          ))}
        </Grid>
      )}

      {previewing && (
        <ProfilePreviewDialog
          profile={previewing}
          open
          onClose={() => setPreviewing(null)}
          reportable={!isMe}
        />
      )}

    </Box>
  );
}
