import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import UploadIcon from "@mui/icons-material/Upload";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Grid from "@mui/material/Grid";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { useNavigate } from "react-router-dom";

import { useAuth } from "../AuthContext";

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
    <Stack spacing={6} alignItems="center" textAlign="center" sx={{ py: 6 }}>
      <Stack spacing={2} alignItems="center">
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
            <Stack direction="row" spacing={2}>
              <Button variant="contained" size="large" onClick={() => navigate("/login")}>
                Log in
              </Button>
              <Button variant="outlined" size="large" onClick={() => navigate("/gallery")}>
                Try it out
              </Button>
            </Stack>
          )}
        </Box>
      </Stack>

      <Grid container spacing={4} maxWidth="md">
        {FEATURES.map((feature) => (
          <Grid key={feature.title} item xs={12} sm={4}>
            <Stack spacing={1} alignItems="center">
              {feature.icon}
              <Typography variant="h6">{feature.title}</Typography>
              <Typography variant="body2" color="text.secondary">
                {feature.description}
              </Typography>
            </Stack>
          </Grid>
        ))}
      </Grid>
    </Stack>
  );
}
