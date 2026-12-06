import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { ApiError, type ComparisonPair, getNextComparison, submitComparison } from "../api";
import ProfileCard from "../components/ProfileCard";
import { useKarmaRules } from "../karmaRules";
import { storeLink } from "../store";

type LoadState =
  | { status: "loading" }
  | { status: "ready"; pair: ComparisonPair }
  | { status: "unavailable"; message: string }
  | { status: "error"; message: string };

export default function ComparePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const rules = useKarmaRules();
  const [submitting, setSubmitting] = useState(false);
  const { setKarma } = useAuth();
  // When the current pair appeared, for the vote's response time.
  const shownAt = useRef(0);

  const loadNextPair = useCallback(() => {
    setState({ status: "loading" });
    getNextComparison()
      .then((pair) => {
        setKarma(pair.voter_karma);
        shownAt.current = performance.now();
        setState({ status: "ready", pair });
      })
      .catch((error) => {
        if (error instanceof ApiError && error.status === 404) {
          setState({ status: "unavailable", message: error.message });
        } else {
          setState({ status: "error", message: "Failed to load profiles to vote on" });
        }
      });
  }, [setKarma]);

  useEffect(() => {
    loadNextPair();
  }, [loadNextPair]);

  const handlePick = async (pair: ComparisonPair, winnerId: string, loserId: string, draw = false) => {
    setSubmitting(true);
    try {
      await submitComparison(winnerId, loserId, {
        draw,
        subjectId: pair.subject_id,
        responseMs: Math.round(performance.now() - shownAt.current),
        shownFirstId: pair.profile_a.id,
      });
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

  const { pair } = state;
  const { profile_a, profile_b } = pair;

  return (
    <Stack spacing={3}>
      <Box textAlign="center">
        <Typography variant="h4">Which profile do you prefer?</Typography>
        <Typography variant="body2" color="text.secondary">
          Tap the left or right side of a photo to move through the album. Each vote earns you
          karma, which you can allocate to your own profiles to get them votes.
          {rules?.checkout_open && (
            <>
              {" "}
              You can also{" "}
              <Link component={RouterLink} to={storeLink("compare")} data-track="compare_store_link">
                get credits
              </Link>
              .
            </>
          )}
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
              <ProfileCard profile={profile} reportable onReported={loadNextPair} />
              <Button
                variant="contained"
                size="large"
                fullWidth
                disabled={submitting}
                data-track="vote_pick"
                data-track-side={index === 0 ? "first" : "second"}
                onClick={() => handlePick(pair, profile.id, other.id)}
              >
                Pick this profile
              </Button>
            </Stack>
          );
        })}
      </Stack>
      <Box display="flex" justifyContent="center">
        <Button
          disabled={submitting}
          data-track="vote_tie"
          onClick={() => handlePick(pair, profile_a.id, profile_b.id, true)}
        >
          Tie / can't decide
        </Button>
      </Box>
    </Stack>
  );
}
