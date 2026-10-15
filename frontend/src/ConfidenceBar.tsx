import Box from "@mui/material/Box";
import Tooltip from "@mui/material/Tooltip";

// Used only when the caller's scale is degenerate (every profile tied, or a
// single profile with no rivals yet) and there's no real range to calibrate
// against. Bounds comfortably contain a brand-new profile's full uncertainty
// range (1500 +/- ~686 at the initial rating deviation of 350).
const FALLBACK_SCALE_MIN = 800;
const FALLBACK_SCALE_MAX = 2200;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

function toPercent(value: number, scaleMin: number, scaleMax: number): number {
  const clamped = clamp(value, scaleMin, scaleMax);
  return ((clamped - scaleMin) / (scaleMax - scaleMin)) * 100;
}

interface ConfidenceBarProps {
  elo: number;
  margin: number;
  // The top- and bottom-ranked profile's elo in the current view, so every
  // bar is calibrated to the actual spread of ratings on screen rather than
  // a fixed scale.
  scaleMin: number;
  scaleMax: number;
  topPercentBest?: number;
  topPercentWorst?: number;
}

export default function ConfidenceBar({
  elo,
  margin,
  scaleMin,
  scaleMax,
  topPercentBest,
  topPercentWorst,
}: ConfidenceBarProps) {
  const [effectiveMin, effectiveMax] =
    scaleMax > scaleMin ? [scaleMin, scaleMax] : [FALLBACK_SCALE_MIN, FALLBACK_SCALE_MAX];
  const low = elo - margin;
  const high = elo + margin;
  const lowPercent = toPercent(low, effectiveMin, effectiveMax);
  const highPercent = toPercent(high, effectiveMin, effectiveMax);
  const pointPercent = toPercent(elo, effectiveMin, effectiveMax);

  // Clamped to the same scale the bar is drawn against, so the tooltip's
  // numbers never claim a range wider than the chart: the lowest-ranked
  // profile's elo is the lowest number that can appear here, and the
  // highest-ranked profile's elo is the highest.
  const clampedLow = clamp(low, effectiveMin, effectiveMax);
  const clampedHigh = clamp(high, effectiveMin, effectiveMax);

  const hasPercentiles = topPercentBest !== undefined && topPercentWorst !== undefined;
  const lowLabel = hasPercentiles
    ? `${Math.round(clampedLow)} (top ${topPercentWorst}%)`
    : `${Math.round(clampedLow)}`;
  const highLabel = hasPercentiles
    ? `${Math.round(clampedHigh)} (top ${topPercentBest}%)`
    : `${Math.round(clampedHigh)}`;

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
