import CheckIcon from "@mui/icons-material/Check";
import OpenInFullIcon from "@mui/icons-material/OpenInFull";
import Box from "@mui/material/Box";
import ButtonBase from "@mui/material/ButtonBase";
import Typography from "@mui/material/Typography";
import { useEffect } from "react";

import type { ProfileCardData } from "../api";
import { LETTERS, SIDE_COLORS, profileHeading } from "../pairLabels";
import AuthImage, { preloadPhotos } from "./AuthImage";

const BADGE = {
  position: "absolute",
  top: 8,
  width: 36,
  height: 36,
  borderRadius: "50%",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
} as const;

/** One of the pair, small enough for both to fit across a phone. Tapping it
 *  opens the whole profile. `result` is set once they've voted. */
export default function PairThumbnail({
  profile,
  index,
  result,
  disabled,
  onOpen,
}: {
  profile: ProfileCardData;
  index: 0 | 1;
  result: "picked" | "passed" | "tied" | null;
  disabled: boolean;
  onOpen: () => void;
}) {
  const color = `${SIDE_COLORS[index]}.main`;
  const heading = profileHeading(profile);
  const cover = profile.photos[0];

  // So the full profile opens with its album ready.
  useEffect(() => preloadPhotos(profile.photos.map((p) => p.photo_id)), [profile.photos]);

  return (
    <ButtonBase
      focusRipple
      disabled={disabled || result !== null}
      aria-label={`View profile ${LETTERS[index]}: ${heading}`}
      data-track="compare_open"
      data-track-side={index === 0 ? "first" : "second"}
      onClick={onOpen}
      sx={{
        minWidth: 0,
        display: "flex",
        flexDirection: "column",
        alignItems: "stretch",
        justifyContent: "flex-start",
        textAlign: "left",
        borderRadius: 4,
        overflow: "hidden",
        bgcolor: "background.paper",
        boxShadow: "0 4px 16px rgba(35,26,46,0.14)",
        opacity: result === "passed" ? 0.45 : 1,
        outline: result === "picked" || result === "tied" ? "4px solid" : "none",
        outlineColor: color,
        "&.Mui-focusVisible": { outline: "3px solid", outlineColor: color, outlineOffset: 2 },
      }}
    >
      <Box sx={{ position: "relative", width: "100%", aspectRatio: "3 / 4", bgcolor: "grey.900" }}>
        {cover && <AuthImage photoId={cover.photo_id} sx={{ width: "100%", height: "100%" }} />}
        <Box sx={{ ...BADGE, left: 8, bgcolor: color, color: "common.white", typography: "h6", border: 2, borderColor: "common.white" }}>
          {LETTERS[index]}
        </Box>
        {result === "picked" && (
          <Box sx={{ ...BADGE, right: 8, bgcolor: "common.white", color }}>
            <CheckIcon />
          </Box>
        )}
      </Box>
      <Box sx={{ p: 1.25, flex: 1, display: "flex", flexDirection: "column" }}>
        <Typography noWrap sx={{ fontWeight: 700 }}>
          {heading}
        </Typography>
        <Typography
          variant="body2"
          color="text.secondary"
          sx={{ display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden", overflowWrap: "anywhere" }}
        >
          {profile.bio || "No bio yet."}
        </Typography>
        {result === null && (
          <Typography
            variant="body2"
            sx={{ mt: "auto", pt: 1, fontWeight: 600, display: "flex", alignItems: "center", gap: 0.75, color: "primary.main" }}
          >
            <OpenInFullIcon sx={{ fontSize: 16 }} />
            Tap to view
          </Typography>
        )}
      </Box>
    </ButtonBase>
  );
}
