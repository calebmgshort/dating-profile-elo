import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Grid from "@mui/material/Grid";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";

import { useAuth } from "../AuthContext";
import { type Profile, listLeaderboard } from "../api";
import ProfilePreviewDialog from "../components/ProfilePreviewDialog";
import ProfileTile from "../components/ProfileTile";

export default function LeaderboardPage() {
  const { user } = useAuth();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [previewing, setPreviewing] = useState<Profile | null>(null);

  useEffect(() => {
    listLeaderboard()
      .then(setProfiles)
      .catch(() => setError("Failed to load the leaderboard"));
  }, [user]);

  const visibleProfiles = useMemo(() => {
    if (!profiles) return profiles;
    return [...profiles].sort((a, b) => a.ranking!.rank - b.ranking!.rank);
  }, [profiles]);

  if (error) return <Alert severity="error">{error}</Alert>;

  if (visibleProfiles === null) {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Leaderboard
      </Typography>

      {visibleProfiles.length === 0 ? (
        <Typography>No profiles have been submitted for rating yet.</Typography>
      ) : (
        <Grid container spacing={2}>
          {visibleProfiles.map((profile) => (
            <Grid key={profile.id} item xs={12} sm={6} md={4} lg={3}>
              <ProfileTile
                card={profile}
                rated={profile}
                ownerUsername={profile.is_mine ? null : profile.owner_username}
                onPreview={() => setPreviewing(profile)}
                trackAs="leaderboard_preview"
                chips={
                  profile.is_mine && (
                    <>
                      <Chip size="small" label={profile.label || "Mine"} />
                      {!user?.is_public && <Chip size="small" variant="outlined" label="Private" />}
                    </>
                  )
                }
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
          reportable={!previewing.is_mine}
        />
      )}
    </Box>
  );
}
