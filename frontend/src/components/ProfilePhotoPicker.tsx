import AddPhotoAlternateIcon from "@mui/icons-material/AddPhotoAlternate";
import ArrowDownwardIcon from "@mui/icons-material/ArrowDownward";
import ArrowUpwardIcon from "@mui/icons-material/ArrowUpward";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import DragIndicatorIcon from "@mui/icons-material/DragIndicator";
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
import {
  DndContext,
  type DragEndEvent,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  closestCenter,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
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
  // A new order from dragging, shown at once while it saves, so the photo
  // doesn't jump back to its old place first.
  const [pendingOrder, setPendingOrder] = useState<string[] | null>(null);

  // Mouse: a small move starts a drag, so a click stays a click. Touch: press
  // and hold first, so a swipe still scrolls the page. Keyboard: focus a
  // photo, Space to pick it up, arrow keys to move it, Space to drop it.
  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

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
      setPendingOrder(null);
    }
  };

  const shown = pendingOrder
    ? pendingOrder.map((id) => photos.find((p) => p.photo_id === id)).filter((p): p is ProfilePhoto => !!p)
    : photos;
  const current = photos.map(({ photo_id, caption }) => ({ photo_id, caption }));

  const move = (from: number, to: number) => {
    const next = [...current];
    const [item] = next.splice(from, 1);
    next.splice(to, 0, item);
    save(next);
  };

  const onDragEnd = ({ active, over }: DragEndEvent) => {
    if (!over || active.id === over.id) return;
    const from = photos.findIndex((p) => p.photo_id === active.id);
    const to = photos.findIndex((p) => p.photo_id === over.id);
    if (from < 0 || to < 0) return;
    setPendingOrder(arrayMove(photos, from, to).map((p) => p.photo_id));
    move(from, to);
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
        The first photo is your cover — it's what people see first, so it matters most. To reorder,
        drag a photo (on a phone, press and hold it first).
      </Typography>

      {error && (
        <Alert severity="error" sx={{ mt: 1 }}>
          {error}
        </Alert>
      )}

      {photos.length > 0 && (
        <DndContext
          sensors={sensors}
          collisionDetection={closestCenter}
          onDragStart={() => setError(null)}
          onDragEnd={onDragEnd}
        >
          <SortableContext items={shown.map((p) => p.photo_id)} strategy={verticalListSortingStrategy}>
            <Stack spacing={2} sx={{ mt: 2 }}>
              {shown.map((photo, i) => (
                <SortablePhotoRow
                  key={photo.photo_id}
                  photo={photo}
                  index={i}
                  count={shown.length}
                  busy={busy}
                  onMove={(to) => move(i, to)}
                  onRemove={() => save(current.filter((_, j) => j !== i))}
                  onCaption={(caption) => save(current.map((p, j) => (j === i ? { ...p, caption } : p)))}
                />
              ))}
            </Stack>
          </SortableContext>
        </DndContext>
      )}

      {photos.length === 0 && (
        <Stack
          alignItems="center"
          spacing={1.5}
          sx={{ mt: 2, py: 4, border: "2px dashed", borderColor: "divider", borderRadius: 2, textAlign: "center" }}
        >
          {addButton(true)}
          <Typography variant="body2" color="text.secondary">
            Pick up to {MAX_PHOTOS}. The first one is your cover.
          </Typography>
        </Stack>
      )}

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

/** One photo on the profile. The thumbnail is the drag handle. */
function SortablePhotoRow({
  photo,
  index,
  count,
  busy,
  onMove,
  onRemove,
  onCaption,
}: {
  photo: ProfilePhoto;
  index: number;
  count: number;
  busy: boolean;
  onMove: (to: number) => void;
  onRemove: () => void;
  onCaption: (caption: string | null) => void;
}) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } = useSortable({
    id: photo.photo_id,
    disabled: busy,
  });

  return (
    <Stack
      ref={setNodeRef}
      direction="row"
      spacing={2}
      alignItems="flex-start"
      sx={{
        position: "relative",
        transform: CSS.Translate.toString(transform),
        transition,
        zIndex: isDragging ? 1 : undefined,
        bgcolor: "background.paper",
        borderRadius: 2,
        boxShadow: isDragging ? 6 : 0,
      }}
    >
      <Box
        ref={setActivatorNodeRef}
        {...attributes}
        {...listeners}
        aria-label={`Photo ${index + 1}${index === 0 ? " (cover)" : ""}. Press Space to move it.`}
        title="Drag to reorder"
        sx={{
          position: "relative",
          flexShrink: 0,
          borderRadius: 2,
          cursor: busy ? undefined : isDragging ? "grabbing" : "grab",
          // No text selection or iOS "save image" menu on press and hold.
          userSelect: "none",
          WebkitUserSelect: "none",
          WebkitTouchCallout: "none",
          touchAction: "manipulation",
          "&:focus-visible": { outline: "3px solid", outlineColor: "primary.main", outlineOffset: 2 },
        }}
      >
        <AuthImage
          photoId={photo.photo_id}
          sx={{ width: 96, height: 128, borderRadius: 2, pointerEvents: "none" }}
        />
        <DragIndicatorIcon
          fontSize="small"
          sx={{
            position: "absolute",
            top: 4,
            left: 4,
            color: "common.white",
            bgcolor: "rgba(0, 0, 0, 0.45)",
            borderRadius: 1,
            pointerEvents: "none",
          }}
        />
      </Box>
      <Box sx={{ flex: 1 }}>
        <TextField
          fullWidth
          size="small"
          label={`Caption${index === 0 ? " (cover)" : ""}`}
          defaultValue={photo.caption ?? ""}
          onBlur={(e) => {
            const caption = e.target.value.trim() || null;
            if (caption !== (photo.caption ?? null)) onCaption(caption);
          }}
        />
        <Stack direction="row" spacing={0.5} sx={{ mt: 0.5 }}>
          <IconButton size="small" aria-label="Move photo earlier" disabled={busy || index === 0} onClick={() => onMove(index - 1)}>
            <ArrowUpwardIcon fontSize="small" />
          </IconButton>
          <IconButton
            size="small"
            aria-label="Move photo later"
            disabled={busy || index === count - 1}
            onClick={() => onMove(index + 1)}
          >
            <ArrowDownwardIcon fontSize="small" />
          </IconButton>
          <IconButton size="small" aria-label="Remove photo from this profile" disabled={busy} onClick={onRemove}>
            <RemoveCircleOutlineIcon fontSize="small" />
          </IconButton>
        </Stack>
      </Box>
    </Stack>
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
