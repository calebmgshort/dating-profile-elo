import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import CardActions from "@mui/material/CardActions";
import CardContent from "@mui/material/CardContent";
import CircularProgress from "@mui/material/CircularProgress";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Link as RouterLink, useNavigate, useSearchParams } from "react-router-dom";

import { type Pack, type ResultCost, getPacks, getResultCost } from "../api";
import { useKarmaRules } from "../karmaRules";
import { formatDollars, pricePerCredit } from "../store";

/** The credit store. Nothing is on sale yet: choosing a pack leads to the
 *  checkout page, whose "Continue to payment" says so (a fake door, to learn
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
          Get your profiles votes sooner, and test several versions at once.
        </Typography>
      </Box>

      <Paper sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          How credits work
        </Typography>
        <Stack component="ul" spacing={0.5} sx={{ m: 0, pl: 2.5 }}>
          <li>
            <Typography variant="body2">
              Each credit is 1 vote, on whichever profiles you choose. Unspent credits can be taken back.
            </Typography>
          </li>
          <li>
            <Typography variant="body2">
              Profiles with credits are shown to voters first, ahead of karma.
            </Typography>
          </li>
          <li>
            <Typography variant="body2">
              Votes come from ordinary voters who can't tell who paid, and at most{" "}
              {rules.paid_votes_per_voter} from any one person.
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
          Packs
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
