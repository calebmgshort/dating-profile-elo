import AccountCircleIcon from "@mui/icons-material/AccountCircle";
import CalculateIcon from "@mui/icons-material/Calculate";
import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import LeaderboardIcon from "@mui/icons-material/Leaderboard";
import PersonIcon from "@mui/icons-material/Person";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import WavingHandIcon from "@mui/icons-material/WavingHand";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Container from "@mui/material/Container";
import IconButton from "@mui/material/IconButton";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { ReactElement } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { AuthProvider, useAuth } from "./AuthContext";
import AccountPage from "./pages/AccountPage";
import ComparePage from "./pages/ComparePage";
import HowItWorksPage from "./pages/HowItWorksPage";
import LeaderboardPage from "./pages/LeaderboardPage";
import LoginPage from "./pages/LoginPage";
import PhotosPage from "./pages/PhotosPage";
import ProfileEditPage from "./pages/ProfileEditPage";
import ProfilesPage from "./pages/ProfilesPage";
import WelcomePage from "./pages/WelcomePage";

const PUBLIC_TABS = [
  { path: "/welcome", label: "Welcome", icon: <WavingHandIcon /> },
  { path: "/leaderboard", label: "Leaderboard", icon: <LeaderboardIcon /> },
  { path: "/how-it-works", label: "How it works", icon: <CalculateIcon /> },
];

const AUTHENTICATED_TABS = [
  { path: "/compare", label: "Vote", icon: <CompareArrowsIcon /> },
  { path: "/profiles", label: "My profiles", icon: <PersonIcon /> },
  { path: "/photos", label: "Photos", icon: <PhotoLibraryIcon /> },
];

function NavBar() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const tabs = user ? [...PUBLIC_TABS, ...AUTHENTICATED_TABS] : PUBLIC_TABS;
  // A profile's own page (/profiles/:id) still highlights "My profiles".
  const currentTab =
    tabs.find((tab) => location.pathname === tab.path || location.pathname.startsWith(`${tab.path}/`))
      ?.path ?? false;

  return (
    <AppBar position="static">
      <Toolbar>
        <Typography variant="h6" noWrap sx={{ mr: 2, flexShrink: 0 }}>
          Profile Ranking
        </Typography>
        <Tabs
          value={currentTab}
          onChange={(_, value: string) => navigate(value)}
          textColor="inherit"
          indicatorColor="secondary"
          variant="scrollable"
          scrollButtons="auto"
          sx={{ flexGrow: 1 }}
        >
          {tabs.map((tab) => (
            <Tab key={tab.path} value={tab.path} label={tab.label} icon={tab.icon} iconPosition="start" />
          ))}
        </Tabs>
        {user ? (
          <>
            <Tooltip title="You earn 1 karma per vote you cast. Each vote one of your active profiles receives costs 1, and active profiles with karma are shown to voters first.">
              <Chip
                label={`${user.karma} karma`}
                size="small"
                variant="outlined"
                sx={{ mr: 2, flexShrink: 0, color: "inherit", borderColor: "currentColor" }}
              />
            </Tooltip>
            <Typography variant="body2" sx={{ mr: 2, display: { xs: "none", lg: "block" } }}>
              {user.email}
            </Typography>
            <Tooltip title="Account">
              <IconButton color="inherit" onClick={() => navigate("/account")} aria-label="Account">
                <AccountCircleIcon />
              </IconButton>
            </Tooltip>
            <Button color="inherit" onClick={logout} sx={{ flexShrink: 0, whiteSpace: "nowrap" }}>
              Log out
            </Button>
          </>
        ) : (
          <Button color="inherit" onClick={() => navigate("/login")} sx={{ flexShrink: 0 }}>
            Log in
          </Button>
        )}
      </Toolbar>
    </AppBar>
  );
}

function RequireAuth({ children }: { children: ReactElement }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" py={8}>
        <CircularProgress />
      </Box>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return children;
}

function DefaultRoute() {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <Box display="flex" justifyContent="center" py={8}>
        <CircularProgress />
      </Box>
    );
  }
  return <Navigate to={user ? "/profiles" : "/welcome"} replace />;
}

function AppShell() {
  const { user, loading } = useAuth();
  const location = useLocation();

  return (
    <>
      <NavBar />
      <Container maxWidth="lg">
        <Box sx={{ py: 4 }}>
          <Routes>
            <Route path="/" element={<DefaultRoute />} />
            <Route path="/welcome" element={<WelcomePage />} />
            <Route path="/leaderboard" element={<LeaderboardPage />} />
            <Route path="/how-it-works" element={<HowItWorksPage />} />
            <Route
              path="/login"
              element={
                loading ? null : user ? <Navigate to={location.state?.from ?? "/"} replace /> : <LoginPage />
              }
            />
            <Route
              path="/compare"
              element={
                <RequireAuth>
                  <ComparePage />
                </RequireAuth>
              }
            />
            <Route
              path="/profiles"
              element={
                <RequireAuth>
                  <ProfilesPage />
                </RequireAuth>
              }
            />
            <Route
              path="/profiles/:profileId"
              element={
                <RequireAuth>
                  <ProfileEditPage />
                </RequireAuth>
              }
            />
            <Route
              path="/photos"
              element={
                <RequireAuth>
                  <PhotosPage />
                </RequireAuth>
              }
            />
            <Route
              path="/account"
              element={
                <RequireAuth>
                  <AccountPage />
                </RequireAuth>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Box>
      </Container>
    </>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppShell />
    </AuthProvider>
  );
}
