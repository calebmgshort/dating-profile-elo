import CakeIcon from "@mui/icons-material/Cake";
import FavoriteBorderIcon from "@mui/icons-material/FavoriteBorder";
import HeightIcon from "@mui/icons-material/Height";
import LocalBarIcon from "@mui/icons-material/LocalBar";
import LocationOnIcon from "@mui/icons-material/LocationOn";
import PersonIcon from "@mui/icons-material/Person";
import SmokingRoomsIcon from "@mui/icons-material/SmokingRooms";
import TranslateIcon from "@mui/icons-material/Translate";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";

import { finishAlbumHint, useAlbumHint } from "../albumHint";
import { GENDER_LABELS, type ProfileCardData } from "../api";
import { type HeightUnit, formatHeight, useHeightUnit } from "../height";
import { profileHeading } from "../pairLabels";
import AuthImage, { preloadPhotos } from "./AuthImage";
import ReportButton from "./ReportDialog";

function infoChips(profile: ProfileCardData, heightUnit: HeightUnit) {
  const chips: { icon: React.ReactElement; label: string }[] = [];
  if (profile.gender) chips.push({ icon: <PersonIcon />, label: GENDER_LABELS[profile.gender] });
  if (profile.city) chips.push({ icon: <LocationOnIcon />, label: profile.city });
  if (profile.height_cm)
    chips.push({ icon: <HeightIcon />, label: formatHeight(profile.height_cm, heightUnit) });
  if (profile.relationship_intent)
    chips.push({ icon: <FavoriteBorderIcon />, label: profile.relationship_intent });
  if (profile.drinking)
    chips.push({ icon: <LocalBarIcon />, label: `Drinks: ${profile.drinking}` });
  if (profile.smoking)
    chips.push({ icon: <SmokingRoomsIcon />, label: `Smokes: ${profile.smoking}` });
  if (profile.kids)
    chips.push({ icon: <CakeIcon />, label: `Kids: ${profile.kids}` });
  if (profile.religion)
    chips.push({ icon: <FavoriteBorderIcon />, label: profile.religion });
  if (profile.politics)
    chips.push({ icon: <FavoriteBorderIcon />, label: profile.politics });
  if (profile.languages.length)
    chips.push({ icon: <TranslateIcon />, label: profile.languages.join(", ") });
  return chips;
}

/** The card exactly as a voter sees it. `reportable` adds a flag button over
 *  the photo to report the profile; `onReported` is called once a report
 *  is sent. `fill` drops the card's frame, for filling a phone's screen. */
export default function ProfileCard({
  profile,
  reportable = false,
  onReported,
  fill = false,
}: {
  profile: ProfileCardData;
  reportable?: boolean;
  onReported?: () => void;
  fill?: boolean;
}) {
  const photos = profile.photos;
  const [index, setIndex] = useState(0);
  const heightUnit = useHeightUnit();
  const current = photos[Math.min(index, Math.max(photos.length - 1, 0))];

  useEffect(() => {
    preloadPhotos(photos.map((p) => p.photo_id));
  }, [photos]);

  const showAlbumHint = useAlbumHint() && photos.length > 1;

  const go = (delta: number) => {
    if (photos.length === 0) return;
    setIndex((i) => (i + delta + photos.length) % photos.length);
    finishAlbumHint();
  };

  const chips = infoChips(profile, heightUnit);
  const heading = profileHeading(profile);

  return (
    <Box
      sx={{
        width: "100%",
        overflow: "hidden",
        bgcolor: "background.paper",
        ...(!fill && { maxWidth: 380, borderRadius: 4, boxShadow: "0 12px 40px rgba(0,0,0,0.18)" }),
      }}
    >
      <Box sx={{ position: "relative", aspectRatio: "3 / 4", bgcolor: "grey.900" }}>
        {current ? (
          <AuthImage
            key={current.photo_id}
            photoId={current.photo_id}
            alt={heading}
            sx={{ width: "100%", height: "100%" }}
          />
        ) : (
          <Box
            sx={{
              width: "100%",
              height: "100%",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              color: "grey.500",
            }}
          >
            No photos yet
          </Box>
        )}

        {photos.length > 1 && (
          <>
            <Box
              data-track="card_photo_previous"
              onClick={() => go(-1)}
              sx={{ position: "absolute", inset: 0, right: "50%", cursor: "pointer" }}
            />
            <Box
              data-track="card_photo_next"
              onClick={() => go(1)}
              sx={{ position: "absolute", inset: 0, left: "50%", cursor: "pointer" }}
            />
            <Stack
              direction="row"
              spacing={0.5}
              sx={{ position: "absolute", top: 8, left: 8, right: 8 }}
            >
              {photos.map((p, i) => (
                <Box
                  key={p.photo_id}
                  sx={{
                    flex: 1,
                    height: 3,
                    borderRadius: 2,
                    bgcolor: i === index ? "common.white" : "rgba(255,255,255,0.4)",
                  }}
                />
              ))}
            </Stack>
            {/* Until they've paged through an album once. */}
            <Box
              aria-hidden
              sx={{
                position: "absolute",
                top: 20,
                left: "50%",
                transform: "translateX(-50%)",
                px: 1.5,
                py: 0.5,
                borderRadius: 999,
                bgcolor: "rgba(0,0,0,0.55)",
                color: "common.white",
                typography: "caption",
                whiteSpace: "nowrap",
                pointerEvents: "none",
                opacity: showAlbumHint ? 1 : 0,
                transition: "opacity 300ms",
              }}
            >
              Tap for more photos
            </Box>
          </>
        )}

        {reportable && (
          <Box sx={{ position: "absolute", top: 16, right: 8, zIndex: 1 }}>
            <ReportButton overlay target={{ type: "profile", id: profile.id, label: "this profile" }} onReported={onReported} />
          </Box>
        )}

        <Box
          sx={{
            position: "absolute",
            left: 0,
            right: 0,
            bottom: 0,
            p: 2,
            pt: 6,
            color: "common.white",
            background:
              "linear-gradient(to top, rgba(0,0,0,0.75), rgba(0,0,0,0))",
          }}
        >
          <Typography variant="h5" fontWeight={700}>
            {heading}
          </Typography>
          {current?.caption && (
            <Typography variant="body2" sx={{ opacity: 0.9 }}>
              {current.caption}
            </Typography>
          )}
        </Box>
      </Box>

      <Box sx={{ p: 2 }}>
        {chips.length > 0 && (
          <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ mb: 1.5 }}>
            {chips.map((chip, i) => (
              <Chip key={i} size="small" icon={chip.icon} label={chip.label} />
            ))}
          </Stack>
        )}
        {profile.bio ? (
          <Typography variant="body1" sx={{ whiteSpace: "pre-wrap" }}>
            {profile.bio}
          </Typography>
        ) : (
          <Typography variant="body2" color="text.secondary">
            No bio yet.
          </Typography>
        )}
      </Box>
    </Box>
  );
}
