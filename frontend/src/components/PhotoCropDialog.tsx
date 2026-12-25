import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Slider from "@mui/material/Slider";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import ZoomInIcon from "@mui/icons-material/ZoomIn";
import ZoomOutIcon from "@mui/icons-material/ZoomOut";
import { useEffect, useState } from "react";
import Cropper, { type Area, type Point } from "react-easy-crop";

import { type PhotoCrop } from "../api";

// Every photo is shown in a 3:4 frame, so that's the only crop on offer.
const ASPECT = 3 / 4;
const MAX_ZOOM = 4;

interface Props {
  /** The picked file to crop; the dialog is open while this is set. */
  file: File | null;
  /** Shown when several files were picked, e.g. "Photo 2 of 3". */
  progress?: string;
  onConfirm: (crop: PhotoCrop) => void;
  onSkip: () => void;
  /** When more photos are waiting: upload this one as cropped and the rest
   *  as they are. */
  onUseRest?: (crop: PhotoCrop) => void;
}

/** Lets the uploader choose the 3:4 part of a photo that everyone sees.
 *  It starts centered, which is what the site used to show on its own. */
export default function PhotoCropDialog({ file, progress, onConfirm, onSkip, onUseRest }: Props) {
  const [url, setUrl] = useState<string | null>(null);
  const [crop, setCrop] = useState<Point>({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [area, setArea] = useState<Area | null>(null);

  useEffect(() => {
    setCrop({ x: 0, y: 0 });
    setZoom(1);
    setArea(null);
    if (!file) {
      setUrl(null);
      return;
    }
    const objectUrl = URL.createObjectURL(file);
    setUrl(objectUrl);
    return () => URL.revokeObjectURL(objectUrl);
  }, [file]);

  const chosen = (): PhotoCrop | null =>
    area && {
      x: Math.round(area.x),
      y: Math.round(area.y),
      width: Math.round(area.width),
      height: Math.round(area.height),
    };

  const confirm = () => {
    const crop = chosen();
    if (crop) onConfirm(crop);
  };

  const useRest = () => {
    const crop = chosen();
    if (crop) onUseRest?.(crop);
  };

  return (
    <Dialog open={file !== null} onClose={onSkip} fullWidth maxWidth="sm">
      <DialogTitle>
        Crop photo
        {progress && (
          <Typography component="span" variant="body2" color="text.secondary" sx={{ ml: 1 }}>
            {progress}
          </Typography>
        )}
      </DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          Drag to move the photo, and zoom to frame it. Raters see what's inside the box.
        </Typography>
        <Box sx={{ position: "relative", height: { xs: 360, sm: 440 }, bgcolor: "grey.900", borderRadius: 1, overflow: "hidden" }}>
          {url && (
            <Cropper
              image={url}
              crop={crop}
              zoom={zoom}
              maxZoom={MAX_ZOOM}
              aspect={ASPECT}
              onCropChange={setCrop}
              onZoomChange={setZoom}
              onCropComplete={(_, pixels) => setArea(pixels)}
            />
          )}
        </Box>
        <Stack direction="row" spacing={2} alignItems="center" sx={{ mt: 2 }}>
          <ZoomOutIcon color="action" />
          <Slider
            aria-label="Zoom"
            value={zoom}
            min={1}
            max={MAX_ZOOM}
            step={0.01}
            onChange={(_, value) => setZoom(value as number)}
          />
          <ZoomInIcon color="action" />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onSkip}>Skip this photo</Button>
        {onUseRest && (
          <Button onClick={useRest} disabled={!area} data-track="crop_use_rest">
            Use the rest as they are
          </Button>
        )}
        <Button variant="contained" onClick={confirm} disabled={!area}>
          Upload
        </Button>
      </DialogActions>
    </Dialog>
  );
}
