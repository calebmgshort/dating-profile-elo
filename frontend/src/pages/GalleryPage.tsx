import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CardMedia from "@mui/material/CardMedia";
import CircularProgress from "@mui/material/CircularProgress";
import Grid from "@mui/material/Grid";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

import { type Photo, photoImageUrl, listPhotos } from "../api";

export default function GalleryPage() {
  const [photos, setPhotos] = useState<Photo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listPhotos()
      .then((result) => {
        setPhotos([...result].sort((a, b) => b.elo - a.elo));
      })
      .catch(() => setError("Failed to load photos"));
  }, []);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (photos === null) {
    return (
      <Box display="flex" justifyContent="center" py={4}>
        <CircularProgress />
      </Box>
    );
  }
  if (photos.length === 0) {
    return <Typography>No photos uploaded yet.</Typography>;
  }

  return (
    <Grid container spacing={2}>
      {photos.map((photo) => (
        <Grid key={photo.id} item xs={12} sm={6} md={4} lg={3}>
          <Card>
            <CardMedia
              component="img"
              image={photoImageUrl(photo.id)}
              alt="Uploaded photo"
              sx={{ height: 240, objectFit: "contain", backgroundColor: "black" }}
            />
            <CardContent>
              <Typography variant="h6">{Math.round(photo.elo)}</Typography>
              <Typography variant="body2" color="text.secondary">
                {photo.games_played} comparison{photo.games_played === 1 ? "" : "s"}
              </Typography>
            </CardContent>
          </Card>
        </Grid>
      ))}
    </Grid>
  );
}
