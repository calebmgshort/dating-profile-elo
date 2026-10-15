import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import CardContent from "@mui/material/CardContent";
import Checkbox from "@mui/material/Checkbox";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import FormControlLabel from "@mui/material/FormControlLabel";
import Grid from "@mui/material/Grid";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";

import { useAuth } from "../AuthContext";
import { type Profile, listLeaderboard } from "../api";
import AuthImage from "../components/AuthImage";
import ProfilePreviewDialog from "../components/ProfilePreviewDialog";
import RatingSummary from "../components/RatingSummary";

export default function LeaderboardPage() {
  const { user } = useAuth();
  const [profiles, setProfiles] = useState<Profile[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [onlyMine, setOnlyMine] = useState(false);
  const [previewing, setPreviewing] = useState<Profile | null>(null);

  useEffect(() => {
    listLeaderboard()
      .then(setProfiles)
      .catch(() => setError("Failed to load the leaderboard"));
  }, [user]);

  const visibleProfiles = useMemo(() => {
    if (!profiles) return profiles;
    const filtered = onlyMine ? profiles.filter((profile) => profile.is_mine) : profiles;
    return [...filtered].sort((a, b) => a.ranking!.rank - b.ranking!.rank);
  }, [profiles, onlyMine]);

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
      {user && (
        <FormControlLabel
          control={<Checkbox checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} />}
          label="Only show my profiles"
          sx={{ mb: 2 }}
        />
      )}

      {visibleProfiles.length === 0 ? (
        <Typography>
          {onlyMine
            ? "You haven't submitted any profiles for rating yet."
            : "No profiles have been submitted for rating yet."}
        </Typography>
      ) : (
        <Grid container spacing={2}>
          {visibleProfiles.map((profile) => {
            const cover = profile.photos[0];
            const name = profile.age ? `${profile.display_name}, ${profile.age}` : profile.display_name;
            return (
              <Grid key={profile.id} item xs={12} sm={6} md={4} lg={3}>
                <Card>
                  <CardActionArea onClick={() => setPreviewing(profile)}>
                    <Box sx={{ aspectRatio: "3 / 4", bgcolor: "grey.900" }}>
                      {cover && (
                        <AuthImage photoId={cover.photo_id} alt={name} sx={{ width: "100%", height: "100%" }} />
                      )}
                    </Box>
                  </CardActionArea>
                  <CardContent>
                    <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                      <Typography variant="subtitle1" fontWeight={600}>
                        {name}
                      </Typography>
                      {profile.is_mine && <Chip size="small" label={profile.label || "Mine"} />}
                      {profile.is_mine && !profile.is_public && (
                        <Chip size="small" variant="outlined" label="Private" />
                      )}
                      {profile.status === "retired" && (
                        <Chip size="small" variant="outlined" label="Retired" />
                      )}
                    </Stack>
                    <RatingSummary profile={profile} />
                  </CardContent>
                </Card>
              </Grid>
            );
          })}
        </Grid>
      )}

      {previewing && (
        <ProfilePreviewDialog profile={previewing} open onClose={() => setPreviewing(null)} />
      )}
    </Box>
  );
}
