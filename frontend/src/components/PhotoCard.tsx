import DeleteIcon from "@mui/icons-material/Delete";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import Box from "@mui/material/Box";
import Card from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CardMedia from "@mui/material/CardMedia";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { ReactNode } from "react";

import ConfidenceBar from "../ConfidenceBar";

interface PhotoCardProps {
  imageUrl: string;
  elo: number;
  margin: number;
  scaleMin: number;
  scaleMax: number;
  topPercentBest?: number;
  topPercentWorst?: number;
  gamesPlayed: number;
  // Precomputed text for the rank/percentile line (e.g. "Rank #1 of 11 · Top
  // 10%" or "Bottom 50%"); omit to hide the line. Kept as plain text rather
  // than structured props since masking and percentile wording differ
  // between the real gallery and the anonymous demo.
  rankLabel?: string;
  extraControl?: ReactNode;
  onDelete?: () => void;
  deleteLabel?: string;
}

export default function PhotoCard({
  imageUrl,
  elo,
  margin,
  scaleMin,
  scaleMax,
  topPercentBest,
  topPercentWorst,
  gamesPlayed,
  rankLabel,
  extraControl,
  onDelete,
  deleteLabel = "Delete photo",
}: PhotoCardProps) {
  return (
    <Card sx={{ position: "relative" }}>
      <CardMedia
        component="img"
        image={imageUrl}
        alt="Uploaded photo"
        sx={{ height: 240, objectFit: "contain", backgroundColor: "black" }}
      />
      <CardContent>
        <Typography variant="h6">{Math.round(elo)}</Typography>
        <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
          <Box sx={{ flexGrow: 1 }}>
            <ConfidenceBar
              elo={elo}
              margin={margin}
              scaleMin={scaleMin}
              scaleMax={scaleMax}
              topPercentBest={topPercentBest}
              topPercentWorst={topPercentWorst}
            />
          </Box>
          <Tooltip title="The shaded band and percentile show a ~95% confidence range for this photo's rating — it narrows as the photo receives more votes.">
            <IconButton size="small" aria-label="What does the confidence range mean?">
              <HelpOutlineIcon fontSize="small" />
            </IconButton>
          </Tooltip>
        </Box>
        <Typography variant="body2" color="text.secondary">
          {gamesPlayed} vote{gamesPlayed === 1 ? "" : "s"}
        </Typography>
        {rankLabel && (
          <Typography variant="body2" color="text.secondary">
            {rankLabel}
          </Typography>
        )}
        {extraControl}
      </CardContent>
      {onDelete && (
        <IconButton
          size="small"
          aria-label={deleteLabel}
          onClick={onDelete}
          sx={{ position: "absolute", bottom: 4, right: 4 }}
        >
          <DeleteIcon fontSize="small" />
        </IconButton>
      )}
    </Card>
  );
}
