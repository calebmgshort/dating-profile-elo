import CloudUploadIcon from "@mui/icons-material/CloudUpload";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import CardMedia from "@mui/material/CardMedia";
import Grid from "@mui/material/Grid";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { type ChangeEvent, useEffect, useRef, useState } from "react";

import {
  confidenceMargin,
  INITIAL_RATING_DEVIATION,
  STARTING_ELO,
  updateRatings,
  updateRatingsDraw,
} from "../elo";
import PhotoCard from "./PhotoCard";

interface DemoPhoto {
  id: string;
  url: string;
  elo: number;
  ratingDeviation: number;
  gamesPlayed: number;
}

function makeId(): string {
  return Math.random().toString(36).slice(2);
}

function sameUnorderedPair(a: [string, string], b: [string, string]): boolean {
  return (a[0] === b[0] && a[1] === b[1]) || (a[0] === b[1] && a[1] === b[0]);
}

function pickPair(photos: DemoPhoto[], avoid: [string, string] | null): [DemoPhoto, DemoPhoto] {
  let a: number;
  let b: number;
  let attempts = 0;
  do {
    a = Math.floor(Math.random() * photos.length);
    do {
      b = Math.floor(Math.random() * photos.length);
    } while (b === a);
    attempts += 1;
  } while (
    avoid &&
    photos.length > 2 &&
    attempts < 10 &&
    sameUnorderedPair([photos[a].id, photos[b].id], avoid)
  );
  return [photos[a], photos[b]];
}

function rankOf(photo: DemoPhoto, all: DemoPhoto[], eloOverride?: number): number {
  const value = eloOverride ?? photo.elo;
  const rank = 1 + all.filter((p) => p.elo > value).length;
  return Math.min(rank, all.length);
}

export default function DemoSandbox() {
  const inputRef = useRef<HTMLInputElement>(null);
  const [photos, setPhotos] = useState<DemoPhoto[]>([]);
  const [pair, setPair] = useState<[DemoPhoto, DemoPhoto] | null>(null);
  const photosRef = useRef(photos);
  photosRef.current = photos;

  useEffect(() => {
    return () => {
      photosRef.current.forEach((photo) => URL.revokeObjectURL(photo.url));
    };
  }, []);

  const refreshPair = (current: DemoPhoto[], justPlayed: [string, string] | null) => {
    setPair(current.length >= 2 ? pickPair(current, justPlayed) : null);
  };

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? []);
    if (files.length === 0) return;
    const added = files.map((file) => ({
      id: makeId(),
      url: URL.createObjectURL(file),
      elo: STARTING_ELO,
      ratingDeviation: INITIAL_RATING_DEVIATION,
      gamesPlayed: 0,
    }));
    setPhotos((current) => {
      const next = [...current, ...added];
      if (!pair) refreshPair(next, null);
      return next;
    });
    if (inputRef.current) inputRef.current.value = "";
  };

  const handleRemove = (photoId: string) => {
    setPhotos((current) => {
      const removed = current.find((p) => p.id === photoId);
      if (removed) URL.revokeObjectURL(removed.url);
      const next = current.filter((p) => p.id !== photoId);
      if (pair && (pair[0].id === photoId || pair[1].id === photoId)) refreshPair(next, null);
      return next;
    });
  };

  const handleReset = () => {
    photos.forEach((photo) => URL.revokeObjectURL(photo.url));
    setPhotos([]);
    setPair(null);
  };

  const handlePick = (winnerId: string, loserId: string, draw = false) => {
    setPhotos((current) => {
      const winner = current.find((p) => p.id === winnerId)!;
      const loser = current.find((p) => p.id === loserId)!;
      const [newWinnerElo, newWinnerRd, newLoserElo, newLoserRd] = draw
        ? updateRatingsDraw(winner.elo, winner.ratingDeviation, loser.elo, loser.ratingDeviation)
        : updateRatings(winner.elo, winner.ratingDeviation, loser.elo, loser.ratingDeviation);
      const next = current.map((p) => {
        if (p.id === winnerId) {
          return { ...p, elo: newWinnerElo, ratingDeviation: newWinnerRd, gamesPlayed: p.gamesPlayed + 1 };
        }
        if (p.id === loserId) {
          return { ...p, elo: newLoserElo, ratingDeviation: newLoserRd, gamesPlayed: p.gamesPlayed + 1 };
        }
        return p;
      });
      refreshPair(next, [winnerId, loserId]);
      return next;
    });
  };

  const ranked = [...photos].sort((a, b) => b.elo - a.elo);
  const scaleMin = photos.length ? Math.min(...photos.map((p) => p.elo)) : 800;
  const scaleMax = photos.length ? Math.max(...photos.map((p) => p.elo)) : 2200;

  return (
    <Stack spacing={3}>
      <Stack spacing={1}>
        <Typography variant="h5">Try it out</Typography>
        <Typography variant="body2" color="text.secondary">
          Upload a couple of your own photos to see how voting and ranking work. Nothing here is
          uploaded or saved anywhere — it's just in your browser, and it's gone if you leave this
          page.
        </Typography>
      </Stack>

      <Stack spacing={1.5}>
        <Typography variant="h6">Upload</Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2} alignItems={{ sm: "center" }}>
          <input
            ref={inputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp,image/gif"
            multiple
            hidden
            onChange={handleFileChange}
          />
          <Box>
            <Button
              variant="outlined"
              startIcon={<CloudUploadIcon />}
              onClick={() => inputRef.current?.click()}
            >
              Add photos
            </Button>
          </Box>
          {photos.length > 0 && (
            <Button color="inherit" onClick={handleReset}>
              Start over
            </Button>
          )}
        </Stack>

        {photos.length === 0 && (
          <Typography color="text.secondary">No photos yet — add at least two to start voting.</Typography>
        )}
        {photos.length === 1 && (
          <Typography color="text.secondary">Add one more photo to start voting.</Typography>
        )}
      </Stack>

      {pair && (
        <Stack spacing={2}>
          <Typography variant="h6">Vote</Typography>
          <Typography variant="subtitle1">Which one is more attractive?</Typography>
          <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
            {[pair[0], pair[1]].map((photo, index) => {
              const other = index === 0 ? pair[1] : pair[0];
              return (
                <Card key={photo.id} sx={{ flex: 1 }}>
                  <CardActionArea onClick={() => handlePick(photo.id, other.id)}>
                    <CardMedia
                      component="img"
                      image={photo.url}
                      alt="Candidate photo"
                      sx={{ maxHeight: 320, objectFit: "contain", backgroundColor: "black" }}
                    />
                  </CardActionArea>
                </Card>
              );
            })}
          </Stack>
          <Box display="flex" justifyContent="center">
            <Button onClick={() => handlePick(pair[0].id, pair[1].id, true)}>
              Tie / can't decide
            </Button>
          </Box>
        </Stack>
      )}

      {photos.length > 0 && (
        <Stack spacing={1.5}>
          <Typography variant="h6">Gallery</Typography>
          <Grid container spacing={2}>
          {ranked.map((photo) => {
            const margin = confidenceMargin(photo.ratingDeviation);
            const rank = rankOf(photo, photos);
            const rankBest = rankOf(photo, photos, photo.elo + margin);
            const rankWorst = rankOf(photo, photos, photo.elo - margin);
            return (
              <Grid key={photo.id} item xs={12} sm={6} md={4} lg={3}>
                <PhotoCard
                  imageUrl={photo.url}
                  elo={photo.elo}
                  margin={margin}
                  scaleMin={scaleMin}
                  scaleMax={scaleMax}
                  topPercentBest={photos.length > 1 ? Math.ceil((rankBest / photos.length) * 100) : undefined}
                  topPercentWorst={photos.length > 1 ? Math.ceil((rankWorst / photos.length) * 100) : undefined}
                  gamesPlayed={photo.gamesPlayed}
                  rankLabel={photos.length > 1 ? `Rank #${rank} of ${photos.length}` : undefined}
                  onDelete={() => handleRemove(photo.id)}
                  deleteLabel="Remove photo"
                />
              </Grid>
            );
          })}
          </Grid>
        </Stack>
      )}
    </Stack>
  );
}
