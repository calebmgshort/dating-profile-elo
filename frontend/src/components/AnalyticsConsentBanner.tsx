import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink } from "react-router-dom";

import { onConsentChange, setAnalyticsConsent, shouldAskConsent } from "../visit";

// Asks visitors in Europe (by time zone) before any usage analytics are
// kept (visit.ts). Nowhere else is asked: there, analytics are on unless the
// browser sends Global Privacy Control or they're turned off on /privacy.
export default function AnalyticsConsentBanner() {
  const [ask, setAsk] = useState(shouldAskConsent);
  useEffect(() => onConsentChange(() => setAsk(shouldAskConsent())), []);
  if (!ask) return null;

  return (
    <Paper
      elevation={6}
      role="region"
      aria-label="Analytics choice"
      sx={{ position: "fixed", bottom: "calc(16px + var(--bottom-bar-height, 0px))", left: 16, right: 16, maxWidth: 640, mx: "auto", p: 2, zIndex: 1300 }}
    >
      <Stack spacing={1.5}>
        <Typography variant="body2">
          Can we count your visits? We'd keep a random ID in your browser to see which pages are used, all on this
          site: no ads, no outside trackers. You can change your mind on the{" "}
          <Link component={RouterLink} to="/privacy">
            Privacy page
          </Link>
          .
        </Typography>
        <Stack direction="row" spacing={1} justifyContent="flex-end">
          <Button onClick={() => setAnalyticsConsent(false)}>No thanks</Button>
          <Button variant="contained" onClick={() => setAnalyticsConsent(true)}>
            Allow
          </Button>
        </Stack>
      </Stack>
    </Paper>
  );
}
