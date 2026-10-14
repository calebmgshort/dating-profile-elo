import CalculateIcon from "@mui/icons-material/Calculate";
import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import WavingHandIcon from "@mui/icons-material/WavingHand";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Container from "@mui/material/Container";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import type { ReactElement } from "react";
import { Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";

import { AuthProvider, useAuth } from "./AuthContext";
import ComparePage from "./pages/ComparePage";
import GalleryPage from "./pages/GalleryPage";
import HowItWorksPage from "./pages/HowItWorksPage";
import LoginPage from "./pages/LoginPage";
import WelcomePage from "./pages/WelcomePage";

const PUBLIC_TABS = [
  { path: "/welcome", label: "Welcome", icon: <WavingHandIcon /> },
  { path: "/gallery", label: "Gallery", icon: <PhotoLibraryIcon /> },
  { path: "/how-it-works", label: "How it works", icon: <CalculateIcon /> },
];

const AUTHENTICATED_TABS = [{ path: "/compare", label: "Vote", icon: <CompareArrowsIcon /> }];

function NavBar() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const tabs = user ? [...PUBLIC_TABS, ...AUTHENTICATED_TABS] : PUBLIC_TABS;
  const currentTab = tabs.some((tab) => tab.path === location.pathname)
    ? location.pathname
    : false;

  return (
    <AppBar position="static">
      <Toolbar>
        <Typography variant="h6" sx={{ mr: 4 }}>
          Attractiveness Ranking
        </Typography>
        <Tabs
          value={currentTab}
          onChange={(_, value: string) => navigate(value)}
          textColor="inherit"
          indicatorColor="secondary"
          sx={{ flexGrow: 1 }}
        >
          {tabs.map((tab) => (
            <Tab key={tab.path} value={tab.path} label={tab.label} icon={tab.icon} iconPosition="start" />
          ))}
        </Tabs>
        {user ? (
          <>
            <Typography variant="body2" sx={{ mr: 2 }}>
              {user.email}
            </Typography>
            <Button color="inherit" onClick={logout}>
              Log out
            </Button>
          </>
        ) : (
          <Button color="inherit" onClick={() => navigate("/login")}>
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
  return <Navigate to={user ? "/gallery" : "/welcome"} replace />;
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
            <Route path="/gallery" element={<GalleryPage />} />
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
