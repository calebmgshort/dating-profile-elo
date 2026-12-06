import CloseIcon from "@mui/icons-material/Close";
import Box from "@mui/material/Box";
import Dialog from "@mui/material/Dialog";
import IconButton from "@mui/material/IconButton";
import Typography from "@mui/material/Typography";

import type { ProfileCardData } from "../api";
import ProfileCard from "./ProfileCard";

/** The immersive, distraction-free preview: the card exactly as a voter sees
 *  it, on a plain backdrop, filling the screen. Opened from the sticky preview
 *  on desktop and the floating button on mobile. */
export default function ProfilePreviewDialog({
  profile,
  open,
  onClose,
  reportable = false,
}: {
  profile: ProfileCardData;
  open: boolean;
  onClose: () => void;
  // Someone else's profile: offer to report it.
  reportable?: boolean;
}) {
  return (
    <Dialog fullScreen open={open} onClose={onClose}>
      <Box
        sx={{
          minHeight: "100%",
          bgcolor: "grey.100",
          py: 4,
          px: 2,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
        }}
      >
        <Box
          sx={{
            width: "100%",
            maxWidth: 380,
            mb: 2,
            display: "flex",
            justifyContent: "flex-end",
          }}
        >
          <IconButton onClick={onClose} aria-label="Close preview">
            <CloseIcon />
          </IconButton>
        </Box>

        <ProfileCard profile={profile} reportable={reportable} />

        <Typography
          variant="caption"
          color="text.secondary"
          sx={{ mt: 2, maxWidth: 380 }}
        >
          Tap the left or right side of the photo to move through the album.
        </Typography>
      </Box>
    </Dialog>
  );
}
