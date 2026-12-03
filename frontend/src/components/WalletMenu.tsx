import AccountBalanceWalletIcon from "@mui/icons-material/AccountBalanceWallet";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import Popover from "@mui/material/Popover";
import Stack from "@mui/material/Stack";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router-dom";

import { type Profile, type User, listMyProfiles } from "../api";
import { karmaSummary, useKarmaRules } from "../karmaRules";
import { storeLink } from "../store";

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** The header's wallet: karma and credits, and where each is allocated. */
export default function WalletMenu({ user }: { user: User }) {
  const navigate = useNavigate();
  const rules = useKarmaRules();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  // Funded profiles, fetched each time the wallet opens so it's never stale.
  const [funded, setFunded] = useState<Profile[] | null>(null);

  const open = (element: HTMLElement) => {
    setAnchor(element);
    setFunded(null);
    listMyProfiles()
      .then((profiles) => setFunded(profiles.filter((profile) => profile.funding !== null)))
      .catch(() => setFunded([]));
  };

  const go = (path: string) => {
    setAnchor(null);
    navigate(path);
  };

  return (
    <>
      <Tooltip title="Wallet">
        <IconButton
          color="inherit"
          data-track="wallet"
          aria-label="Wallet"
          aria-haspopup="dialog"
          aria-expanded={anchor !== null}
          onClick={(event) => open(event.currentTarget)}
        >
          <AccountBalanceWalletIcon />
        </IconButton>
      </Tooltip>
      <Popover
        open={anchor !== null}
        anchorEl={anchor}
        onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
      >
        <Box sx={{ p: 2, width: 300, maxWidth: "calc(100vw - 32px)" }}>
          <Stack spacing={2}>
            <Balance
              name="Karma"
              amount={user.karma}
              about={rules ? `Earned by voting: ${rules.karma_per_vote_cast} per vote.` : "Earned by voting."}
              action="Vote"
              track="wallet_vote"
              onAction={() => go("/compare")}
            />
            {rules?.checkout_open || user.credits > 0 ? (
              <Balance
                name="Credits"
                amount={user.credits}
                about="Get your profiles votes sooner."
                action="Get credits"
                track="wallet_get_credits"
                onAction={() => go(storeLink("header"))}
              />
            ) : (
              <Typography variant="caption" color="text.secondary">
                Credits come later, once enough people are voting for them to make a difference.{" "}
                <Link
                  component={RouterLink}
                  to={storeLink("header")}
                  onClick={() => setAnchor(null)}
                  data-track="wallet_credits_later"
                >
                  About credits
                </Link>
              </Typography>
            )}
          </Stack>
          <Divider sx={{ my: 2 }} />
          <Typography variant="subtitle2" gutterBottom>
            Allocated
          </Typography>
          {funded === null ? (
            <Typography variant="body2" color="text.secondary">
              Loading…
            </Typography>
          ) : funded.length === 0 ? (
            <Typography variant="body2" color="text.secondary">
              Nothing yet. Allocate {rules?.checkout_open || user.credits > 0 ? "karma or credits" : "karma"} on a
              profile's page to get it votes.
            </Typography>
          ) : (
            <Stack spacing={0.5}>
              {funded.map((profile) => (
                <Typography key={profile.id} variant="body2">
                  <Link
                    component={RouterLink}
                    to={`/profiles/${profile.id}`}
                    onClick={() => setAnchor(null)}
                    data-track="wallet_profile"
                  >
                    {profile.label || "Untitled"}
                  </Link>
                  : {plural(profile.votes_remaining, "vote")} left ({profile.funding})
                </Typography>
              ))}
            </Stack>
          )}
          {rules && (
            <>
              <Divider sx={{ my: 2 }} />
              <Typography variant="caption" color="text.secondary" component="p">
                {karmaSummary(rules)}
              </Typography>
            </>
          )}
        </Box>
      </Popover>
    </>
  );
}

function Balance(props: {
  name: string;
  amount: number;
  about: string;
  action: string;
  track: string;
  onAction: () => void;
}) {
  return (
    <Stack direction="row" alignItems="center" spacing={1}>
      <Box sx={{ flexGrow: 1 }}>
        <Typography fontWeight={600}>
          {props.name}: {props.amount}
        </Typography>
        <Typography variant="caption" color="text.secondary">
          {props.about}
        </Typography>
      </Box>
      <Button size="small" variant="outlined" data-track={props.track} onClick={props.onAction} sx={{ flexShrink: 0 }}>
        {props.action}
      </Button>
    </Stack>
  );
}
