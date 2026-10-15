import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";

import ConfidenceBar from "../ConfidenceBar";
import type { Profile } from "../api";
import { CONFIDENCE_INTERVAL_STD_DEVS } from "../elo";
import { displayRank, rankLabel } from "../ranking";

/** A rated profile's number: rating, ~95% confidence bar, vote count and
 *  rank. Only meaningful once the profile has been submitted. */
export default function RatingSummary({ profile }: { profile: Profile }) {
  const { ranking } = profile;
  if (!ranking) return null;
  const display = ranking.total_profiles > 1 ? displayRank(ranking) : undefined;
  const label = rankLabel(profile);

  return (
    <Box>
      <Typography variant="h6">{Math.round(profile.elo)}</Typography>
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
        <Box sx={{ flexGrow: 1 }}>
          <ConfidenceBar
            elo={profile.elo}
            margin={CONFIDENCE_INTERVAL_STD_DEVS * profile.rating_deviation}
            // Computed across every rated profile in the system (including
            // ones this viewer can't see), so every bar shares one true scale.
            scaleMin={ranking.global_min_elo}
            scaleMax={ranking.global_max_elo}
            topPercentBest={display?.topPercentBest}
            topPercentWorst={display?.topPercentWorst}
          />
        </Box>
        <Tooltip title="The shaded band and percentile show a ~95% confidence range for this profile's rating — it narrows as the profile receives more votes.">
          <IconButton size="small" aria-label="What does the confidence range mean?">
            <HelpOutlineIcon fontSize="small" />
          </IconButton>
        </Tooltip>
      </Box>
      <Typography variant="body2" color="text.secondary">
        {profile.games_played} vote{profile.games_played === 1 ? "" : "s"}
      </Typography>
      {label && (
        <Typography variant="body2" color="text.secondary">
          {label}
        </Typography>
      )}
    </Box>
  );
}
