import Box from "@mui/material/Box";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useTheme } from "@mui/material/styles";
import { useState } from "react";

export interface Series {
  label: string;
  color: string;
  points: { x: number; y: number }[];
}

interface LineChartProps {
  series: Series[];
  xLabel: string;
  yLabel: string;
  yMin: number;
  yMax: number;
  // Logarithmic x spacing keeps early checkpoints (100, 250, ...) from
  // bunching up against the axis next to later ones (2000).
  logX?: boolean;
  xTicks: number[];
  yTicks: number[];
  formatY: (y: number) => string;
  // A dashed horizontal reference line, e.g. the 95% target.
  reference?: { y: number; label: string };
  ariaLabel: string;
}

const WIDTH = 640;
const HEIGHT = 300;
const MARGIN = { top: 16, right: 24, bottom: 44, left: 56 };

export default function LineChart({
  series,
  xLabel,
  yLabel,
  yMin,
  yMax,
  logX = false,
  xTicks,
  yTicks,
  formatY,
  reference,
  ariaLabel,
}: LineChartProps) {
  const theme = useTheme();
  const [hoverX, setHoverX] = useState<number | null>(null);

  const xs = series[0].points.map((point) => point.x);
  const transform = logX ? Math.log : (x: number) => x;
  const xMin = transform(Math.min(...xs));
  const xMax = transform(Math.max(...xs));
  const plotWidth = WIDTH - MARGIN.left - MARGIN.right;
  const plotHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const scaleX = (x: number) => MARGIN.left + ((transform(x) - xMin) / (xMax - xMin)) * plotWidth;
  const scaleY = (y: number) =>
    MARGIN.top + (1 - (Math.min(yMax, Math.max(yMin, y)) - yMin) / (yMax - yMin)) * plotHeight;

  const ink = theme.palette.text.secondary;
  const grid = theme.palette.divider;

  // Snap hover to the nearest data x, so the tooltip always shows real values.
  function onPointerMove(event: React.PointerEvent<SVGRectElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const svgX = MARGIN.left + ((event.clientX - box.left) / box.width) * plotWidth;
    let nearest = xs[0];
    for (const x of xs) {
      if (Math.abs(scaleX(x) - svgX) < Math.abs(scaleX(nearest) - svgX)) nearest = x;
    }
    setHoverX(nearest);
  }

  const hovered = hoverX === null
    ? null
    : series.map((s) => ({ ...s, point: s.points.find((p) => p.x === hoverX)! }));

  return (
    <Box>
      <Stack direction="row" spacing={3} flexWrap="wrap" useFlexGap sx={{ mb: 1 }}>
        {series.map((s) => (
          <Stack key={s.label} direction="row" spacing={1} alignItems="center">
            <Box sx={{ width: 16, height: 3, borderRadius: 2, bgcolor: s.color }} />
            <Typography variant="body2" color="text.secondary">
              {s.label}
            </Typography>
          </Stack>
        ))}
      </Stack>
      <Box sx={{ position: "relative" }}>
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} width="100%" role="img" aria-label={ariaLabel}>
          {yTicks.map((tick) => (
            <g key={tick}>
              <line x1={MARGIN.left} x2={WIDTH - MARGIN.right} y1={scaleY(tick)} y2={scaleY(tick)} stroke={grid} />
              <text x={MARGIN.left - 8} y={scaleY(tick)} textAnchor="end" dominantBaseline="middle" fontSize={12} fill={ink}>
                {formatY(tick)}
              </text>
            </g>
          ))}
          {xTicks.map((tick) => (
            <text key={tick} x={scaleX(tick)} y={HEIGHT - MARGIN.bottom + 18} textAnchor="middle" fontSize={12} fill={ink}>
              {tick}
            </text>
          ))}
          <text x={MARGIN.left + plotWidth / 2} y={HEIGHT - 6} textAnchor="middle" fontSize={12} fill={ink}>
            {xLabel}
          </text>
          <text
            transform={`translate(14 ${MARGIN.top + plotHeight / 2}) rotate(-90)`}
            textAnchor="middle"
            fontSize={12}
            fill={ink}
          >
            {yLabel}
          </text>
          {reference && (
            <g>
              <line
                x1={MARGIN.left}
                x2={WIDTH - MARGIN.right}
                y1={scaleY(reference.y)}
                y2={scaleY(reference.y)}
                stroke={theme.palette.text.primary}
                strokeDasharray="4 4"
              />
              <text x={WIDTH - MARGIN.right - 4} y={scaleY(reference.y) + 16} textAnchor="end" fontSize={12} fill={theme.palette.text.primary}>
                {reference.label}
              </text>
            </g>
          )}
          {hoverX !== null && (
            <line x1={scaleX(hoverX)} x2={scaleX(hoverX)} y1={MARGIN.top} y2={MARGIN.top + plotHeight} stroke={ink} strokeOpacity={0.4} />
          )}
          {series.map((s) => (
            <g key={s.label}>
              <polyline
                points={s.points.map((p) => `${scaleX(p.x)},${scaleY(p.y)}`).join(" ")}
                fill="none"
                stroke={s.color}
                strokeWidth={2}
                strokeLinejoin="round"
              />
              {s.points.length <= 12 &&
                s.points.map((p) => (
                  <circle
                    key={p.x}
                    cx={scaleX(p.x)}
                    cy={scaleY(p.y)}
                    r={p.x === hoverX ? 5 : 4}
                    fill={s.color}
                    stroke={theme.palette.background.paper}
                    strokeWidth={2}
                  />
                ))}
            </g>
          ))}
          <rect
            x={MARGIN.left}
            y={MARGIN.top}
            width={plotWidth}
            height={plotHeight}
            fill="transparent"
            onPointerMove={onPointerMove}
            onPointerLeave={() => setHoverX(null)}
          />
        </svg>
        {hovered && hoverX !== null && (
          <Box
            sx={{
              position: "absolute",
              top: 8,
              left: `${(scaleX(hoverX) / WIDTH) * 100}%`,
              transform: scaleX(hoverX) > WIDTH / 2 ? "translateX(calc(-100% - 12px))" : "translateX(12px)",
              bgcolor: "background.paper",
              border: 1,
              borderColor: "divider",
              borderRadius: 1,
              boxShadow: 2,
              px: 1.5,
              py: 1,
              pointerEvents: "none",
              whiteSpace: "nowrap",
            }}
          >
            <Typography variant="caption" color="text.secondary">
              {xLabel}: {hoverX}
            </Typography>
            {hovered.map((s) => (
              <Stack key={s.label} direction="row" spacing={1} alignItems="center">
                <Box sx={{ width: 8, height: 8, borderRadius: "50%", bgcolor: s.color }} />
                <Typography variant="body2">
                  {s.label}: <strong>{formatY(s.point.y)}</strong>
                </Typography>
              </Stack>
            ))}
          </Box>
        )}
      </Box>
    </Box>
  );
}
