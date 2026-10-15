import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";

import { ApiError, type ComparisonPair, getNextComparison, submitComparison } from "../api";
import ProfileCard from "../components/ProfileCard";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; pair: ComparisonPair }
  | { status: "unavailable"; message: string }
  | { status: "error"; message: string };

export default function ComparePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [submitting, setSubmitting] = useState(false);

  const loadNextPair = useCallback(() => {
    setState({ status: "loading" });
    getNextComparison()
      .then((pair) => setState({ status: "ready", pair }))
      .catch((error) => {
        if (error instanceof ApiError && error.status === 404) {
          setState({ status: "unavailable", message: error.message });
        } else {
          setState({ status: "error", message: "Failed to load profiles to vote on" });
        }
      });
  }, []);

  useEffect(() => {
    loadNextPair();
  }, [loadNextPair]);

  const handlePick = async (winnerId: string, loserId: string, draw = false) => {
    setSubmitting(true);
    try {
      await submitComparison(winnerId, loserId, draw);
      loadNextPair();
    } catch {
      setState({ status: "error", message: "Failed to submit your pick" });
    } finally {
      setSubmitting(false);
    }
  };

  if (state.status === "loading") {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }

  if (state.status === "unavailable") {
    return <Alert severity="info">{state.message}</Alert>;
  }

  if (state.status === "error") {
    return <Alert severity="error">{state.message}</Alert>;
  }

  const { profile_a, profile_b } = state.pair;

  return (
    <Stack spacing={3}>
      <Box textAlign="center">
        <Typography variant="h4">Which profile would you swipe right on?</Typography>
        <Typography variant="body2" color="text.secondary">
          Tap the left or right side of a photo to move through the album.
        </Typography>
      </Box>
      <Stack
        direction={{ xs: "column", md: "row" }}
        spacing={4}
        justifyContent="center"
        alignItems={{ xs: "center", md: "flex-start" }}
      >
        {[profile_a, profile_b].map((profile, index) => {
          const other = index === 0 ? profile_b : profile_a;
          return (
            <Stack
              key={profile.id}
              spacing={2}
              alignItems="center"
              sx={{ width: "100%", maxWidth: 380, opacity: submitting ? 0.6 : 1 }}
            >
              <ProfileCard profile={profile} />
              <Button
                variant="contained"
                size="large"
                fullWidth
                disabled={submitting}
                onClick={() => handlePick(profile.id, other.id)}
              >
                Pick this profile
              </Button>
            </Stack>
          );
        })}
      </Stack>
      <Box display="flex" justifyContent="center">
        <Button disabled={submitting} onClick={() => handlePick(profile_a.id, profile_b.id, true)}>
          Tie / can't decide
        </Button>
      </Box>
    </Stack>
  );
}
