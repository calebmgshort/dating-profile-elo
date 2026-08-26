import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import CardMedia from "@mui/material/CardMedia";
import CircularProgress from "@mui/material/CircularProgress";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";

import { ApiError, type ComparisonPair, photoImageUrl, getNextComparison, submitComparison } from "../api";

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
          setState({ status: "error", message: "Failed to load photos to vote on" });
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

  const { photo_a, photo_b } = state.pair;

  return (
    <Stack spacing={2}>
      <Typography variant="h4">Which one is more attractive?</Typography>
      <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
        {[photo_a, photo_b].map((photo, index) => {
          const other = index === 0 ? photo_b : photo_a;
          return (
            <Card key={photo.id} sx={{ flex: 1, opacity: submitting ? 0.6 : 1 }}>
              <CardActionArea
                disabled={submitting}
                onClick={() => handlePick(photo.id, other.id)}
              >
                <CardMedia
                  component="img"
                  image={photoImageUrl(photo.id)}
                  alt="Candidate photo"
                  sx={{ maxHeight: 480, objectFit: "contain", backgroundColor: "black" }}
                />
              </CardActionArea>
            </Card>
          );
        })}
      </Stack>
      <Box display="flex" justifyContent="center">
        <Button
          disabled={submitting}
          onClick={() => handlePick(photo_a.id, photo_b.id, true)}
        >
          Tie / can't decide
        </Button>
      </Box>
    </Stack>
  );
}
