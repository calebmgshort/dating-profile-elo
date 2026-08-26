import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";

// Fixed scale shared by every bar, so band widths are directly comparable
// across cards. Bounds comfortably contain a brand-new photo's full
// uncertainty range (1500 +/- ~686 at the initial rating deviation of 350).
const SCALE_MIN = 800;
const SCALE_MAX = 2200;

function toPercent(value: number): number {
  const clamped = Math.min(SCALE_MAX, Math.max(SCALE_MIN, value));
  return ((clamped - SCALE_MIN) / (SCALE_MAX - SCALE_MIN)) * 100;
}

interface ConfidenceBarProps {
  elo: number;
  margin: number;
  topPercentBest?: number;
  topPercentWorst?: number;
}

export default function ConfidenceBar({ elo, margin, topPercentBest, topPercentWorst }: ConfidenceBarProps) {
  const low = elo - margin;
  const high = elo + margin;
  const lowPercent = toPercent(low);
  const highPercent = toPercent(high);
  const pointPercent = toPercent(elo);

  const hasPercentiles = topPercentBest !== undefined && topPercentWorst !== undefined;
  const lowLabel = hasPercentiles ? `${Math.round(low)} (top ${topPercentWorst}%)` : `${Math.round(low)}`;
  const highLabel = hasPercentiles ? `${Math.round(high)} (top ${topPercentBest}%)` : `${Math.round(high)}`;

  return (
    <Tooltip title={`${lowLabel} – ${highLabel}`}>
      <Box
        sx={{
          position: "relative",
          height: 8,
          borderRadius: 4,
          backgroundColor: "action.hover",
          my: 0.5,
        }}
      >
        <Box
          sx={{
            position: "absolute",
            left: `${lowPercent}%`,
            width: `${highPercent - lowPercent}%`,
            height: "100%",
            borderRadius: 4,
            backgroundColor: "primary.main",
            opacity: 0.35,
          }}
        />
        <Box
          sx={{
            position: "absolute",
            left: `${pointPercent}%`,
            top: -2,
            width: 3,
            height: 12,
            borderRadius: 1,
            backgroundColor: "primary.main",
            transform: "translateX(-50%)",
          }}
        />
      </Box>
    </Tooltip>
  );
}
