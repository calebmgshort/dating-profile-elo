import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import LeaderboardIcon from "@mui/icons-material/Leaderboard";
import LockIcon from "@mui/icons-material/Lock";
import PersonIcon from "@mui/icons-material/Person";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Grid from "@mui/material/Grid";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import Logo from "../components/Logo";

const FEATURES = [
  {
    icon: <PersonIcon fontSize="large" />,
    title: "Build",
    description:
      "Upload your photos once, then build dating profiles from them — as many variants as you like.",
  },
  {
    icon: <LockIcon fontSize="large" />,
    title: "Submit",
    description:
      "Submit a profile for rating and feedback. It's locked from then on, so everyone judges the same thing.",
  },
  {
    icon: <CompareArrowsIcon fontSize="large" />,
    title: "Vote",
    description: "People pick between two profiles, just as they'd see them on a dating app.",
  },
  {
    icon: <LeaderboardIcon fontSize="large" />,
    title: "Rank",
    description: "Each vote refines a real rating, with a confidence range — see which variant wins.",
  },
];

export default function WelcomePage() {
  const { user } = useAuth();
  const navigate = useNavigate();

  return (
    <Stack spacing={6} sx={{ py: 6 }}>
      {!user && (
        <Typography variant="body1" color="text.secondary" textAlign="center">
          Already have an account?{" "}
          <Link component="button" variant="body1" data-track="welcome_log_in" onClick={() => navigate("/login")}>
            Log in
          </Link>
        </Typography>
      )}

      <Stack spacing={2} alignItems="center" textAlign="center">
        <Logo color="primary" sx={{ fontSize: 72 }} />
        <Typography variant="h3">Profile Lab</Typography>
        <Typography variant="h6" color="text.secondary" sx={{ maxWidth: 560 }}>
          Find out which version of your dating profile works best. Real people compare
          profiles head-to-head, exactly as they'd see them on the apps.
        </Typography>
        <Stack spacing={1} alignItems="center">
          {user ? (
            <Button variant="contained" size="large" data-track="welcome_home" onClick={() => navigate("/")}>
              Go to Home
            </Button>
          ) : (
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
              {/* No account needed to vote: votes count once they sign up. */}
              <Button variant="contained" size="large" data-track="welcome_start_voting" onClick={() => navigate("/compare")}>
                Start voting
              </Button>
              <Button
                variant="outlined"
                size="large"
                data-track="welcome_get_started"
                onClick={() => navigate("/login", { state: { signup: true } })}
              >
                Sign up
              </Button>
            </Stack>
          )}
          <Link component="button" variant="body2" data-track="welcome_leaderboard" onClick={() => navigate("/leaderboard")}>
            Check out the leaderboard
          </Link>
        </Stack>
      </Stack>

      <Container maxWidth="md" sx={{ alignSelf: "center" }}>
        <Grid container spacing={4}>
          {FEATURES.map((feature) => (
            <Grid key={feature.title} item xs={12} sm={6} md={3}>
              <Stack spacing={1} alignItems="center" textAlign="center">
                {feature.icon}
                <Typography variant="h6">{feature.title}</Typography>
                <Typography variant="body2" color="text.secondary">
                  {feature.description}
                </Typography>
              </Stack>
            </Grid>
          ))}
        </Grid>
        <Typography variant="body2" color="text.secondary" textAlign="center" sx={{ mt: 4 }}>
          Curious how ratings are calculated, and how we know they're accurate?{" "}
          <Link component="button" variant="body2" data-track="welcome_how_it_works" onClick={() => navigate("/how-it-works")}>
            See how it works
          </Link>
        </Typography>
      </Container>
    </Stack>
  );
}
