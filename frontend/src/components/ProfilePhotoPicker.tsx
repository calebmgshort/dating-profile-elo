import AddPhotoAlternateIcon from "@mui/icons-material/AddPhotoAlternate";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import RemoveCircleOutlineIcon from "@mui/icons-material/RemoveCircleOutline";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import ButtonBase from "@mui/material/ButtonBase";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Grid from "@mui/material/Grid";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { ApiError, type LibraryPhoto, type Profile, type ProfilePhoto, listLibrary, setProfilePhotos } from "../api";
import AuthImage from "./AuthImage";
import PhotoUploadButton from "./PhotoUploadButton";

const MAX_PHOTOS = 6;

interface Props {
  profileId: string;
  photos: ProfilePhoto[];
  onChange: (profile: Profile) => void;
}

export default function ProfilePhotoPicker({ profileId, photos, onChange }: Props) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [libraryOpen, setLibraryOpen] = useState(false);
  // With nothing in the library, "Add photos" goes straight to the file
  // picker: an empty library dialog is just a detour. Null until known.
  const [libraryEmpty, setLibraryEmpty] = useState<boolean | null>(null);
  // The row being dragged, to reorder by drag and drop.
  const [dragging, setDragging] = useState<number | null>(null);

  useEffect(() => {
    listLibrary()
      .then((library) => setLibraryEmpty(library.length === 0))
      .catch(() => setLibraryEmpty(false));
  }, []);

  // Every edit is the whole new list, saved at once.
  const save = async (next: { photo_id: string; caption: string | null }[]) => {
    setBusy(true);
    setError(null);
    try {
      onChange(await setProfilePhotos(profileId, next));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  };

  const current = photos.map(({ photo_id, caption }) => ({ photo_id, caption }));

  const move = (from: number, to: number) => {
    const next = [...current];
    const [item] = next.splice(from, 1);
    next.splice(to, 0, item);
    save(next);
  };

  const room = MAX_PHOTOS - photos.length;

  // The photos land on this profile in the order they were picked.
  const addUploaded = (uploaded: LibraryPhoto[]) => {
    if (uploaded.length === 0) return;
    setLibraryEmpty(false);
    save([...current, ...uploaded.map((photo) => ({ photo_id: photo.id, caption: null }))].slice(0, MAX_PHOTOS));
  };

  const addButton = (big: boolean) => {
    const props = {
      variant: big ? ("contained" as const) : ("outlined" as const),
      size: big ? ("large" as const) : ("small" as const),
      startIcon: <AddPhotoAlternateIcon />,
      disabled: busy || room <= 0 || libraryEmpty === null,
      children: big ? "Add your photos" : "Add photos",
    };
    return libraryEmpty ? (
      <PhotoUploadButton
        {...props}
        data-track={big ? "photo_picker_upload_first" : "photo_picker_upload_direct"}
        maxFiles={room}
        onAllUploaded={addUploaded}
        onError={setError}
      />
    ) : (
      <Button {...props} data-track="photo_picker_open" onClick={() => setLibraryOpen(true)} />
    );
  };

  return (
    <Box>
      <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 1 }}>
        <Typography variant="subtitle1" fontWeight={600}>
          Photos ({photos.length}/{MAX_PHOTOS})
        </Typography>
        {photos.length > 0 && addButton(false)}
      </Stack>

      <Typography variant="caption" color="text.secondary">
        The first photo is your cover — it's what people see first, so it matters most. Drag photos
        to reorder them.
      </Typography>

      {error && (
        <Alert severity="error" sx={{ mt: 1 }}>
          {error}
        </Alert>
      )}

      <Stack spacing={2} sx={{ mt: 2 }}>
        {photos.map((photo, i) => (
          <Stack
            key={photo.photo_id}
            direction="row"
            spacing={2}
            alignItems="flex-start"
            onDragOver={(e) => {
              if (dragging !== null) e.preventDefault();
            }}
            onDrop={(e) => {
              e.preventDefault();
              if (dragging !== null && dragging !== i) move(dragging, i);
              setDragging(null);
            }}
            sx={{ opacity: dragging === i ? 0.4 : 1 }}
          >
            {/* The photo is the handle: dragging it moves the row. */}
            <Box
              draggable={!busy}
              title="Drag to reorder"
              onDragStart={(e) => {
                setDragging(i);
                e.dataTransfer.effectAllowed = "move";
              }}
              onDragEnd={() => setDragging(null)}
              sx={{ flexShrink: 0, cursor: busy ? undefined : "grab" }}
            >
              <AuthImage
                photoId={photo.photo_id}
                sx={{ width: 96, height: 128, borderRadius: 2, pointerEvents: "none" }}
              />
            </Box>
            <Box sx={{ flex: 1 }}>
              <TextField
                fullWidth
                size="small"
                label={`Caption${i === 0 ? " (cover)" : ""}`}
                defaultValue={photo.caption ?? ""}
                onBlur={(e) => {
                  const caption = e.target.value.trim() || null;
                  if (caption !== (photo.caption ?? null)) {
                    save(current.map((p, j) => (j === i ? { ...p, caption } : p)));
                  }
                }}
              />
              <Stack direction="row" spacing={0.5} sx={{ mt: 0.5 }}>
                <IconButton
                  size="small"
                  aria-label="Move photo earlier"
                  disabled={busy || i === 0}
                  onClick={() => move(i, i - 1)}
                >
                  <ArrowUpwardIcon fontSize="small" />
                </IconButton>
                <IconButton
                  size="small"
                  aria-label="Move photo later"
                  disabled={busy || i === photos.length - 1}
                  onClick={() => move(i, i + 1)}
                >
                  <ArrowDownwardIcon fontSize="small" />
                </IconButton>
                <IconButton
                  size="small"
                  aria-label="Remove photo from this profile"
                  disabled={busy}
                  onClick={() => save(current.filter((_, j) => j !== i))}
                >
                  <RemoveCircleOutlineIcon fontSize="small" />
                </IconButton>
              </Stack>
            </Box>
          </Stack>
        ))}
        {photos.length === 0 && (
          <Stack
            alignItems="center"
            spacing={1.5}
            sx={{ py: 4, border: "2px dashed", borderColor: "divider", borderRadius: 2, textAlign: "center" }}
          >
            {addButton(true)}
            <Typography variant="body2" color="text.secondary">
              Pick up to {MAX_PHOTOS}. The first one is your cover.
            </Typography>
          </Stack>
        )}
      </Stack>

      <LibraryDialog
        open={libraryOpen}
        onClose={() => setLibraryOpen(false)}
        selectedIds={new Set(photos.map((p) => p.photo_id))}
        room={room}
        onAdd={(photoIds) => {
          setLibraryOpen(false);
          save([...current, ...photoIds.map((photo_id) => ({ photo_id, caption: null }))]);
        }}
      />
    </Box>
  );
}

function LibraryDialog({
  open,
  onClose,
  selectedIds,
  room,
  onAdd,
}: {
  open: boolean;
  onClose: () => void;
  selectedIds: Set<string>;
  room: number;
  onAdd: (photoIds: string[]) => void;
}) {
  const [library, setLibrary] = useState<LibraryPhoto[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setPicked([]);
    setError(null);
    listLibrary()
      .then(setLibrary)
      .catch(() => setError("Failed to load your photos"));
  }, [open]);

  const toggle = (photoId: string) =>
    setPicked((current) =>
      current.includes(photoId)
        ? current.filter((id) => id !== photoId)
        : current.length < room
          ? [...current, photoId]
          : current,
    );

  return (
    <Dialog open={open} onClose={onClose} fullWidth maxWidth="md">
      <DialogTitle>Add photos from your library</DialogTitle>
      <DialogContent>
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 2 }}>
          <Typography variant="body2" color="text.secondary">
            Pick up to {room} more. They're added in the order you pick them. Nudity and
            children are prohibited (see the{" "}
            <Link component={RouterLink} to="/terms" target="_blank">
              photo rules
            </Link>
            ).
          </Typography>
          <PhotoUploadButton
            data-track="photo_picker_upload"
            size="small"
            variant="outlined"
            onUploaded={(photo) => {
              setLibrary((current) => (current ? [photo, ...current] : [photo]));
              setPicked((current) => (current.length < room ? [...current, photo.id] : current));
            }}
            onError={setError}
          >
            Upload new
          </PhotoUploadButton>
        </Stack>
        {error && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {error}
          </Alert>
        )}
        {library?.length === 0 && (
          <Typography color="text.secondary">Your library is empty — upload some photos.</Typography>
        )}
        <Grid container spacing={1}>
          {library?.map((photo) => {
            const alreadyOn = selectedIds.has(photo.id);
            const order = picked.indexOf(photo.id);
            return (
              <Grid key={photo.id} item xs={4} sm={3} md={2}>
                <ButtonBase
                  disabled={alreadyOn}
                  onClick={() => toggle(photo.id)}
                  sx={{
                    position: "relative",
                    width: "100%",
                    borderRadius: 1,
                    overflow: "hidden",
                    opacity: alreadyOn ? 0.35 : 1,
                    outline: order >= 0 ? "3px solid" : "none",
                    outlineColor: "primary.main",
                  }}
                >
                  <AuthImage photoId={photo.id} sx={{ width: "100%", aspectRatio: "3 / 4" }} />
                  {order >= 0 && (
                    <CheckCircleIcon
                      color="primary"
                      sx={{ position: "absolute", top: 4, right: 4, bgcolor: "common.white", borderRadius: "50%" }}
                    />
                  )}
                </ButtonBase>
              </Grid>
            );
          })}
        </Grid>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" disabled={picked.length === 0} data-track="photo_picker_add" onClick={() => onAdd(picked)}>
          Add {picked.length || ""}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
