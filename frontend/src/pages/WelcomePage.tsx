import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import UploadIcon from "@mui/icons-material/Upload";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Container from "@mui/material/Container";
import Divider from "@mui/material/Divider";
import Grid from "@mui/material/Grid";
import Link from "@mui/material/Link";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";
import DemoSandbox from "../components/DemoSandbox";

const FEATURES = [
  {
    icon: <UploadIcon fontSize="large" />,
    title: "Upload",
    description: "Add your own photos and choose whether to share them publicly.",
  },
  {
    icon: <CompareArrowsIcon fontSize="large" />,
    title: "Vote",
    description: "Head-to-head matchups refine every photo's rating over time.",
  },
  {
    icon: <PhotoLibraryIcon fontSize="large" />,
    title: "Leaderboard",
    description: "See how public photos stack up, ranked by rating confidence.",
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
          <Link component="button" variant="body1" onClick={() => navigate("/login")}>
            Log in
          </Link>
        </Typography>
      )}

      <Stack spacing={2} alignItems="center" textAlign="center">
        <Typography variant="h3">Attractiveness Ranking</Typography>
        <Typography variant="h6" color="text.secondary" sx={{ maxWidth: 560 }}>
          Vote on your photos head-to-head to find your most attractive shots for your dating or social media profile.
        </Typography>
        <Box>
          {user ? (
            <Button variant="contained" size="large" onClick={() => navigate("/gallery")}>
              Go to gallery
            </Button>
          ) : (
            <Link component="button" variant="body2" onClick={() => navigate("/gallery")}>
              Check out the public gallery
            </Link>
          )}
        </Box>
      </Stack>

      <Container maxWidth="md" sx={{ alignSelf: "center" }}>
        <Grid container spacing={4}>
          {FEATURES.map((feature) => (
            <Grid key={feature.title} item xs={12} sm={4}>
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
          <Link component="button" variant="body2" onClick={() => navigate("/how-it-works")}>
            See how it works
          </Link>
        </Typography>
      </Container>

      <Divider />
      <DemoSandbox />
    </Stack>
  );
}
