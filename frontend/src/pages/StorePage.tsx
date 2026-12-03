import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActions from "@mui/material/CardActions";
import CardContent from "@mui/material/CardContent";
import Checkbox from "@mui/material/Checkbox";
import CircularProgress from "@mui/material/CircularProgress";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { type Pack, type ResultCost, askForCreditsEmail, getPacks, getResultCost } from "../api";
import { useKarmaRules } from "../karmaRules";
import { formatDollars, pricePerCredit } from "../store";

/** The credit store. Nothing is on sale yet. While checkout is closed (until
 *  the site is big enough for credits to be worth buying), it explains
 *  credits, shows the planned prices and offers an email when they're
 *  available. Once open, choosing a pack leads to the checkout page, whose
 *  "Continue to payment" says payments aren't live (a fake door, to learn
 *  whether anyone would pay; see docs/design/karma-store.md). */
export default function StorePage() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const from = params.get("from");
  const rules = useKarmaRules();
  const [packs, setPacks] = useState<Pack[] | null>(null);
  const [resultCost, setResultCost] = useState<ResultCost | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    getPacks()
      .then(setPacks)
      .catch(() => setError(true));
    getResultCost()
      .then(setResultCost)
      .catch(() => {});
  }, []);

  if (error) {
    return <Alert severity="error">The store couldn't be loaded. Please try again later.</Alert>;
  }
  if (!rules || !packs) {
    return (
      <Box display="flex" justifyContent="center" py={8}>
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Stack spacing={3} sx={{ maxWidth: 760, mx: "auto" }}>
      <Box>
        <Typography variant="h4" gutterBottom>
          Credits
        </Typography>
        <Typography color="text.secondary">
          {rules.checkout_open
            ? "Get your profiles votes sooner, and test several versions at once."
            : "Not on sale yet."}
        </Typography>
      </Box>

      {!rules.checkout_open && <ComingLater />}

      <Paper sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          {rules.checkout_open ? "How credits work" : "How credits will work"}
        </Typography>
        <Stack component="ul" spacing={0.5} sx={{ m: 0, pl: 2.5 }}>
          <li>
            <Typography variant="body2">
              Each credit is 1 vote, on whichever profiles you choose. Unspent credits can be taken back.
            </Typography>
          </li>
          <li>
            <Typography variant="body2">
              Profiles with credits are shown to voters more often than those running on karma.
            </Typography>
          </li>
          <li>
            <Typography variant="body2">
              Votes come from ordinary voters who can't tell who paid, spread over as many different people as
              possible.
            </Typography>
          </li>
          <li>
            <Typography variant="body2">
              <strong>Paying gets you an answer sooner, never a different answer.</strong>
            </Typography>
          </li>
        </Stack>
      </Paper>

      {resultCost && (
        <Paper sx={{ p: 3 }}>
          <Typography variant="h6" gutterBottom>
            What a result typically takes
          </Typography>
          <Typography variant="body2">
            About {resultCost.median_votes} votes for a reliable rating, some of them free.
          </Typography>
          {resultCost.source === "simulation" && (
            <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1 }}>
              Estimated from simulation for now.
            </Typography>
          )}
        </Paper>
      )}

      <Box>
        <Typography variant="h6" gutterBottom>
          {rules.checkout_open ? "Packs" : "Planned prices"}
        </Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
          {packs.map((pack) => (
            <Card key={pack.id} variant="outlined" sx={{ flex: 1 }}>
              <CardContent>
                <Typography variant="h5">{pack.credits} credits</Typography>
                <Typography variant="h6">{formatDollars(pack.price_cents)}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {pricePerCredit(pack)} per credit
                </Typography>
              </CardContent>
              {rules.checkout_open && (
                <CardActions>
                  <Button
                    variant="contained"
                    fullWidth
                    data-track="store_pack"
                    data-track-pack={pack.id}
                    data-track-from={from ?? ""}
                    onClick={() =>
                      navigate(`/checkout?pack=${pack.id}${from ? `&from=${encodeURIComponent(from)}` : ""}`)
                    }
                  >
                    Choose
                  </Button>
                </CardActions>
              )}
            </Card>
          ))}
        </Stack>
      </Box>

      <Typography variant="body2" color="text.secondary">
        Full details:{" "}
        <Link component={RouterLink} to="/how-it-works">
          How it works
        </Link>
      </Typography>
    </Stack>
  );
}

/** While checkout is closed: why there's nothing to buy, and an optional
 *  email for when there is. */
function ComingLater() {
  const { user } = useAuth();
  const [asked, setAsked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  const ask = async () => {
    setBusy(true);
    setError(false);
    try {
      await askForCreditsEmail(null);
      setAsked(true);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Alert severity="info">
      <Typography variant="body2" gutterBottom>
        Credits will go on sale once enough people are voting for them to make a real difference. Until then,
        karma is all you need: vote to earn it, and allocate it to as many of your profiles as you like.
      </Typography>
      <FormControlLabel
        control={<Checkbox checked={asked} disabled={asked || busy} onChange={ask} data-track="store_notify" />}
        label={
          <Typography variant="body2">
            Email me when credits are available{" "}
            <Typography component="span" variant="body2" color="text.secondary">
              (optional)
            </Typography>
          </Typography>
        }
      />
      {asked && user?.email && (
        <Typography variant="body2" color="text.secondary">
          We'll email {user.email}.
        </Typography>
      )}
      {error && (
        <Typography variant="body2" color="error">
          That didn't go through. Please try again.
        </Typography>
      )}
    </Alert>
  );
}
