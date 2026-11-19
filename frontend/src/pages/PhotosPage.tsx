import AddPhotoAlternateIcon from "@mui/icons-material/AddPhotoAlternate";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActions from "@mui/material/CardActions";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Grid from "@mui/material/Grid";
import IconButton from "@mui/material/IconButton";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useCallback, useEffect, useState } from "react";

import { ApiError, type LibraryPhoto, deletePhoto, listLibrary } from "../api";
import AuthImage from "../components/AuthImage";
import PhotoUploadButton from "../components/PhotoUploadButton";

function usageLabel(photo: LibraryPhoto): string {
  const count = photo.profile_ids.length;
  if (count === 0) return "Not on any profile";
  return `On ${count} profile${count === 1 ? "" : "s"}`;
}

export default function PhotosPage() {
  const [photos, setPhotos] = useState<LibraryPhoto[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<LibraryPhoto | null>(null);
  const [deleting, setDeleting] = useState(false);

  const refresh = useCallback(() => {
    listLibrary()
      .then(setPhotos)
      .catch(() => setError("Failed to load your photos"));
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      await deletePhoto(pendingDelete.id);
      setPhotos((current) => current?.filter((photo) => photo.id !== pendingDelete.id) ?? null);
      setPendingDelete(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to delete photo");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <Box>
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
        <Typography variant="h4">Your photos</Typography>
        <PhotoUploadButton
          data-track="photos_upload"
          onUploaded={(photo) => setPhotos((current) => (current ? [photo, ...current] : [photo]))}
          onError={setError}
          startIcon={<AddPhotoAlternateIcon />}
          variant="contained"
        >
          Upload photos
        </PhotoUploadButton>
      </Stack>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
        Upload once, then use any photo on as many profiles as you like. Only you see this
        library; a photo is shown to others only once a profile using it is submitted for
        rating. Location data is stripped on upload. Only upload photos of yourself.
      </Typography>
      <Alert severity="warning" sx={{ mb: 3 }}>
        Photos containing nudity or children are not allowed.
      </Alert>

      {error && (
        <Alert severity="error" sx={{ mb: 2 }} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      {photos === null ? (
        <Box display="flex" justifyContent="center" py={4}>
          <CircularProgress />
        </Box>
      ) : photos.length === 0 ? (
        <Typography color="text.secondary">No photos yet. Upload a few to start building profiles.</Typography>
      ) : (
        <Grid container spacing={2}>
          {photos.map((photo) => (
            <Grid key={photo.id} item xs={6} sm={4} md={3} lg={2}>
              <Card variant="outlined">
                <AuthImage photoId={photo.id} sx={{ width: "100%", aspectRatio: "3 / 4" }} />
                <CardActions sx={{ justifyContent: "space-between", pl: 1.5 }}>
                  <Typography variant="caption" color="text.secondary">
                    {usageLabel(photo)}
                  </Typography>
                  <IconButton
                    size="small"
                    aria-label="Delete photo"
                    data-track="photos_delete"
                    onClick={() => setPendingDelete(photo)}
                  >
                    <DeleteOutlineIcon fontSize="small" />
                  </IconButton>
                </CardActions>
              </Card>
            </Grid>
          ))}
        </Grid>
      )}

      <Dialog open={pendingDelete !== null} onClose={() => setPendingDelete(null)}>
        <DialogTitle>Delete photo?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            {pendingDelete?.locked
              ? "This photo is on a profile that's been submitted for rating, and submitted profiles " +
                "can't change — so it stays on that profile. It will be removed from your library " +
                "and from any drafts using it."
              : pendingDelete && pendingDelete.profile_ids.length > 0
                ? "This will remove the photo from your library and from every draft using it. " +
                  "This cannot be undone."
                : "This will permanently delete this photo. This cannot be undone."}
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPendingDelete(null)} disabled={deleting}>
            Cancel
          </Button>
          <Button onClick={confirmDelete} color="error" disabled={deleting} data-track="photos_delete_confirm">
            Delete
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
}
