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
  width: 36,
  height: 36,
  borderRadius: "50%",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
} as const;

/** How one of the pair did in the vote, once there's been one. */
export type PairResult = "picked" | "passed" | "tied" | null;

/** The frame of one of the pair, small or full size: faded when the other
 *  was picked, outlined in its letter's color when picked or tied. */
export function pairFrameSx(index: 0 | 1, result: PairResult) {
  const color = `${SIDE_COLORS[index]}.main`;
  return {
    borderRadius: 4,
    opacity: result === "passed" ? 0.45 : 1,
    outline: result === "picked" || result === "tied" ? "4px solid" : "none",
    outlineColor: color,
  } as const;
}

/** The letter over one of the pair's photos, and a tick once it's picked.
 *  `top` clears whatever else is along the photo's top edge. */
export function PairBadges({ index, result, top = 8 }: { index: 0 | 1; result: PairResult; top?: number }) {
  const color = `${SIDE_COLORS[index]}.main`;
  return (
    <>
      <Box
        aria-hidden
        sx={{ ...BADGE, top, left: 8, zIndex: 1, bgcolor: color, color: "common.white", typography: "h6", border: 2, borderColor: "common.white", pointerEvents: "none" }}
      >
        {LETTERS[index]}
      </Box>
      {result === "picked" && (
        <Box aria-hidden sx={{ ...BADGE, top, left: 52, zIndex: 1, bgcolor: "common.white", color, pointerEvents: "none" }}>
          <CheckIcon />
        </Box>
      )}
    </>
  );
}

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
  result: PairResult;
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
        ...pairFrameSx(index, result),
        overflow: "hidden",
        bgcolor: "background.paper",
        boxShadow: "0 4px 16px rgba(35,26,46,0.14)",
        "&.Mui-focusVisible": { outline: "3px solid", outlineColor: color, outlineOffset: 2 },
      }}
    >
      <Box sx={{ position: "relative", width: "100%", aspectRatio: "3 / 4", bgcolor: "grey.900" }}>
        {cover && <AuthImage photoId={cover.photo_id} sx={{ width: "100%", height: "100%" }} />}
        <PairBadges index={index} result={result} />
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
