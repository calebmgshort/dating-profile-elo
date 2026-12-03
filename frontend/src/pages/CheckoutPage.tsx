import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import CircularProgress from "@mui/material/CircularProgress";
import Divider from "@mui/material/Divider";
import FormControlLabel from "@mui/material/FormControlLabel";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useEffect, useState } from "react";
import { Navigate, Link as RouterLink, useSearchParams } from "react-router-dom";

import { useAuth } from "../AuthContext";
import { type Pack, askForCreditsEmail, getPacks, recordPurchaseIntent } from "../api";
import { useKarmaRules } from "../karmaRules";
import { formatDollars, pricePerCredit } from "../store";

/** The order summary for one pack. Built as it will be once payments are
 *  live, except that "Continue to payment" only records the click and says
 *  payments aren't live yet. When they are, it will go to Stripe Checkout. */
export default function CheckoutPage() {
  const [params] = useSearchParams();
  const packId = params.get("pack");
  const from = params.get("from");
  const [pack, setPack] = useState<Pack | null | undefined>(undefined);
  const [continued, setContinued] = useState(false);
  const [busy, setBusy] = useState(false);
  const rules = useKarmaRules();

  useEffect(() => {
    getPacks()
      .then((packs) => setPack(packs.find((p) => p.id === packId) ?? null))
      .catch(() => setPack(null));
  }, [packId]);

  if (pack === undefined || rules === null) {
    return (
      <Box display="flex" justifyContent="center" py={8}>
        <CircularProgress />
      </Box>
    );
  }
  // No such pack, or checkout isn't open yet: the store explains.
  if (pack === null || !rules.checkout_open) {
    return <Navigate to={`/store${from ? `?from=${encodeURIComponent(from)}` : ""}`} replace />;
  }

  const continueToPayment = async () => {
    setBusy(true);
    // Whether or not it's recorded, the person should hear the truth.
    await recordPurchaseIntent(pack.id, from).catch(() => {});
    setBusy(false);
    setContinued(true);
  };

  return (
    <Stack spacing={3} sx={{ maxWidth: 520, mx: "auto" }}>
      <Typography variant="h4">Checkout</Typography>
      <Paper sx={{ p: 3 }}>
        <Typography variant="h6" gutterBottom>
          Order summary
        </Typography>
        <Stack spacing={1}>
          <Row label="Pack" value={`${pack.credits} credits`} />
          <Row label="Price per credit" value={pricePerCredit(pack)} />
          <Divider />
          <Row label="Total" value={formatDollars(pack.price_cents)} bold />
        </Stack>
      </Paper>

      {continued ? (
        <NotLiveYet pack={pack} />
      ) : (
        <Box>
          <Button
            variant="contained"
            size="large"
            fullWidth
            disabled={busy}
            data-track="checkout_continue"
            data-track-pack={pack.id}
            onClick={continueToPayment}
          >
            Continue to payment
          </Button>
          <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 1, textAlign: "center" }}>
            Payment will be handled by Stripe. Your card details go to Stripe, never to us.
          </Typography>
        </Box>
      )}

      <Link component={RouterLink} to={`/store${from ? `?from=${encodeURIComponent(from)}` : ""}`} variant="body2">
        Back to the store
      </Link>
    </Stack>
  );
}

function Row({ label, value, bold }: { label: string; value: string; bold?: boolean }) {
  return (
    <Stack direction="row" justifyContent="space-between">
      <Typography fontWeight={bold ? 600 : undefined}>{label}</Typography>
      <Typography fontWeight={bold ? 600 : undefined}>{value}</Typography>
    </Stack>
  );
}

function NotLiveYet({ pack }: { pack: Pack }) {
  const { user } = useAuth();
  const [asked, setAsked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);

  const ask = async () => {
    setBusy(true);
    setError(false);
    try {
      await askForCreditsEmail(pack.id);
      setAsked(true);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Alert severity="info">
      <Typography fontWeight={600} gutterBottom>
        Payments aren't live yet.
      </Typography>
      <Typography variant="body2" gutterBottom>
        You weren't charged, and no credits were added. You're one of the people helping us decide whether
        to build this. Thanks for your interest.
      </Typography>
      <FormControlLabel
        control={<Checkbox checked={asked} disabled={asked || busy} onChange={ask} data-track="checkout_notify" />}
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
