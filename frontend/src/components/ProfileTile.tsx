import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardActionArea from "@mui/material/CardActionArea";
import CardContent from "@mui/material/CardContent";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";
import { Link as RouterLink } from "react-router-dom";

import type { Profile, ProfileCardData } from "../api";
import AuthImage from "./AuthImage";
import RatingSummary from "./RatingSummary";

/** A profile in a grid: its cover photo (click to see the whole card), its
 *  name, and - only when `rated` is given - its rating. Used by the
 *  leaderboard and user pages. */
export default function ProfileTile({
  card,
  rated,
  ownerUsername,
  chips,
  footer,
  onPreview,
  trackAs,
}: {
  card: ProfileCardData;
  rated?: Profile | null;
  // Shown as a link to their page.
  ownerUsername?: string | null;
  chips?: ReactNode;
  footer?: ReactNode;
  onPreview: () => void;
  trackAs: string;
}) {
  const cover = card.photos[0];
  const name = card.age ? `${card.display_name}, ${card.age}` : card.display_name;
  return (
    <Card>
      <CardActionArea data-track={trackAs} onClick={onPreview}>
        <Box sx={{ aspectRatio: "3 / 4", bgcolor: "grey.900" }}>
          {cover && <AuthImage photoId={cover.photo_id} alt={name} sx={{ width: "100%", height: "100%" }} />}
        </Box>
      </CardActionArea>
      <CardContent>
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Typography variant="subtitle1" fontWeight={600}>
            {name}
          </Typography>
          {chips}
        </Stack>
        {ownerUsername && (
          <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
            by{" "}
            <Link component={RouterLink} to={`/u/${ownerUsername}`} underline="hover" data-track="profile_owner_link">
              {ownerUsername}
            </Link>
          </Typography>
        )}
        {rated && <RatingSummary profile={rated} />}
        {footer}
      </CardContent>
    </Card>
  );
}
