import DeleteIcon from "@mui/icons-material/Delete";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActions from "@mui/material/CardActions";
import CardContent from "@mui/material/CardContent";
import CardMedia from "@mui/material/CardMedia";
import Checkbox from "@mui/material/Checkbox";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Divider from "@mui/material/Divider";
import FormControlLabel from "@mui/material/FormControlLabel";
import Grid from "@mui/material/Grid";
import IconButton from "@mui/material/IconButton";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useAuth } from "../AuthContext";
import { deletePhoto, photoImageUrl, listPhotos, setPhotoVisibility } from "../api";
import UploadForm from "../components/UploadForm";
import ConfidenceBar from "../ConfidenceBar";
import { type DisplayPhoto, withDisplayRank } from "../ranking";

const CONFIDENCE_INTERVAL_STD_DEVS = 1.96; // standard deviations covering ~95% of a normal distribution

export default function GalleryPage() {
  const { user } = useAuth();
  const [photos, setPhotos] = useState<DisplayPhoto[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [onlyMine, setOnlyMine] = useState(false);
  const [photoPendingDelete, setPhotoPendingDelete] = useState<DisplayPhoto | null>(null);
  const [deleting, setDeleting] = useState(false);

  const refresh = useCallback(() => {
    listPhotos()
      .then((result) => setPhotos(withDisplayRank(result)))
      .catch(() => setError("Failed to load photos"));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const visiblePhotos = useMemo(() => {
    if (!photos) return photos;
    const filtered = onlyMine ? photos.filter((photo) => photo.owner_id === user?.id) : photos;
    return [...filtered].sort((a, b) => a.rank - b.rank);
  }, [photos, onlyMine, user]);

  const handleToggleVisibility = async (photoId: string, nextIsPublic: boolean) => {
    const updated = await setPhotoVisibility(photoId, nextIsPublic);
    setPhotos((current) =>
      current
        ? current.map((photo) => (photo.id === photoId ? { ...photo, is_public: updated.is_public } : photo))
        : current,
    );
  };

  const handleConfirmDelete = async () => {
    if (!photoPendingDelete) return;
    setDeleting(true);
    try {
      await deletePhoto(photoPendingDelete.id);
      setPhotos((current) =>
        current ? current.filter((photo) => photo.id !== photoPendingDelete.id) : current,
      );
      setPhotoPendingDelete(null);
    } catch {
      setError("Failed to delete photo");
    } finally {
      setDeleting(false);
    }
  };

  if (error) return <Alert severity="error">{error}</Alert>;

  return (
    <Box>
      {user && (
        <>
          <UploadForm onUploaded={refresh} />
          <Divider sx={{ my: 3 }} />
        </>
      )}

      {visiblePhotos === null ? (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress />
        </Box>
      ) : (
        <>
          {user && (
            <FormControlLabel
              control={
                <Checkbox checked={onlyMine} onChange={(e) => setOnlyMine(e.target.checked)} />
              }
              label="Only show my photos"
              sx={{ mb: 2 }}
            />
          )}

          {visiblePhotos.length === 0 ? (
            <Typography>
              {onlyMine ? "You haven't uploaded any photos yet." : "No photos uploaded yet."}
            </Typography>
          ) : (
            <Grid container spacing={2}>
              {visiblePhotos.map((photo) => (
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
                      <ConfidenceBar
                        elo={photo.elo}
                        margin={CONFIDENCE_INTERVAL_STD_DEVS * photo.rating_deviation}
                      />
                      <Typography variant="body2" color="text.secondary">
                        {photo.games_played} vote{photo.games_played === 1 ? "" : "s"}
                      </Typography>
                      {photo.total_photos > 1 && (
                        <Typography variant="body2" color="text.secondary">
                          {photo.masked
                            ? "Bottom 50%"
                            : `Rank #${photo.rank} of ${photo.total_photos} · Top ${photo.topPercent}%`}
                        </Typography>
                      )}
                      {photo.owner_id === user?.id && (
                        <FormControlLabel
                          control={
                            <Switch
                              size="small"
                              checked={photo.is_public}
                              onChange={(e) => handleToggleVisibility(photo.id, e.target.checked)}
                            />
                          }
                          label={photo.is_public ? "Public" : "Private"}
                        />
                      )}
                    </CardContent>
                    {photo.owner_id === user?.id && (
                      <CardActions>
                        <IconButton
                          size="small"
                          aria-label="Delete photo"
                          onClick={() => setPhotoPendingDelete(photo)}
                        >
                          <DeleteIcon fontSize="small" />
                        </IconButton>
                      </CardActions>
                    )}
                  </Card>
                </Grid>
              ))}
            </Grid>
          )}
        </>
      )}

      <Dialog open={photoPendingDelete !== null} onClose={() => setPhotoPendingDelete(null)}>
        <DialogTitle>Delete photo?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            This will permanently delete this photo. This cannot be undone.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPhotoPendingDelete(null)} disabled={deleting}>
            Cancel
          </Button>
          <Button onClick={handleConfirmDelete} color="error" disabled={deleting}>
            Delete
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
