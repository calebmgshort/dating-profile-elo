import AccountCircleIcon from "@mui/icons-material/AccountCircle";
import AdminPanelSettingsIcon from "@mui/icons-material/AdminPanelSettings";
import CalculateIcon from "@mui/icons-material/Calculate";
import CompareArrowsIcon from "@mui/icons-material/CompareArrows";
import ForumIcon from "@mui/icons-material/Forum";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import LeaderboardIcon from "@mui/icons-material/Leaderboard";
import LogoutIcon from "@mui/icons-material/Logout";
import PersonIcon from "@mui/icons-material/Person";
import PhotoLibraryIcon from "@mui/icons-material/PhotoLibrary";
import RateReviewIcon from "@mui/icons-material/RateReview";
import SettingsIcon from "@mui/icons-material/Settings";
import AppBar from "@mui/material/AppBar";
import Badge from "@mui/material/Badge";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Container from "@mui/material/Container";
import Divider from "@mui/material/Divider";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import ListItemIcon from "@mui/material/ListItemIcon";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { type ReactElement, useEffect, useState } from "react";
import { Navigate, Route, Link as RouterLink, Routes, useLocation, useNavigate } from "react-router-dom";

import { track } from "./analytics";
import { AuthProvider, useAuth } from "./AuthContext";
import { NotificationsProvider, useNotifications } from "./notifications";
import Logo from "./components/Logo";
import NotificationsMenu from "./components/NotificationsMenu";
import VerifyEmailBanner from "./components/VerifyEmailBanner";
import WalletMenu from "./components/WalletMenu";
import AccountPage from "./pages/AccountPage";
import AdminPage from "./pages/AdminPage";
import CheckoutPage from "./pages/CheckoutPage";
import ComparePage from "./pages/ComparePage";
import ContactPage from "./pages/ContactPage";
import FeedbackPage from "./pages/FeedbackPage";
import GiveFeedbackPage from "./pages/GiveFeedbackPage";
import HowItWorksPage from "./pages/HowItWorksPage";
import LeaderboardPage from "./pages/LeaderboardPage";
import LoginPage from "./pages/LoginPage";
import PhotosPage from "./pages/PhotosPage";
import ProfileEditPage from "./pages/ProfileEditPage";
import ProfilesPage from "./pages/ProfilesPage";
import StorePage from "./pages/StorePage";
import UnsubscribePage from "./pages/UnsubscribePage";
import UserPage from "./pages/UserPage";
import VerifyEmailPage from "./pages/VerifyEmailPage";
import WelcomePage from "./pages/WelcomePage";

type NavTab = { path: string; label: string; icon: ReactElement };

const LEADERBOARD_TAB = { path: "/leaderboard", label: "Leaderboard", icon: <LeaderboardIcon /> };
const CONTACT_TAB = { path: "/contact", label: "Contact", icon: <MailOutlineIcon /> };

// The welcome page is reached through the logo, and How it works through the
// footer once logged in, to keep the bar short.
const PUBLIC_TABS: NavTab[] = [
  LEADERBOARD_TAB,
  { path: "/how-it-works", label: "How it works", icon: <CalculateIcon /> },
  CONTACT_TAB,
];

const AUTHENTICATED_TABS: NavTab[] = [
  { path: "/compare", label: "Vote", icon: <CompareArrowsIcon /> },
  { path: "/give-feedback", label: "Give feedback", icon: <RateReviewIcon /> },
  { path: "/feedback", label: "Feedback", icon: <ForumIcon /> },
  { path: "/profiles", label: "My profiles", icon: <PersonIcon /> },
  { path: "/photos", label: "Photos", icon: <PhotoLibraryIcon /> },
  LEADERBOARD_TAB,
  CONTACT_TAB,
];

// Only for the accounts in ADMIN_EMAILS.
const ADMIN_TAB = { path: "/admin", label: "Admin", icon: <AdminPanelSettingsIcon /> };

// Contact links say where they came from, for context on bug reports.
function contactLink(fromPath: string): string {
  return fromPath === "/contact" ? "/contact" : `/contact?from=${encodeURIComponent(fromPath)}`;
}

function NavBar() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const { state: notifications } = useNotifications();
  const tabs = user ? (user.is_admin ? [...AUTHENTICATED_TABS, ADMIN_TAB] : AUTHENTICATED_TABS) : PUBLIC_TABS;
  // A profile's own page (/profiles/:id) still highlights "My profiles".
  const currentTab =
    tabs.find((tab) => location.pathname === tab.path || location.pathname.startsWith(`${tab.path}/`))
      ?.path ?? false;

  return (
    <AppBar position="static">
      <Toolbar>
        <Box
          component={RouterLink}
          to="/"
          aria-label="Profile Lab home"
          data-track="nav_logo"
          sx={{
            mr: 2,
            flexShrink: 0,
            display: "flex",
            alignItems: "center",
            gap: 1,
            color: "inherit",
            textDecoration: "none",
          }}
        >
          <Logo sx={{ fontSize: 30 }} />
          <Typography variant="h6" noWrap component="span" sx={{ fontWeight: 600 }}>
            Profile Lab
          </Typography>
        </Box>
        <Tabs
          value={currentTab}
          onChange={(_, value: string) =>
            navigate(value === CONTACT_TAB.path ? contactLink(location.pathname) : value)
          }
          textColor="inherit"
          indicatorColor="secondary"
          variant="scrollable"
          scrollButtons="auto"
          sx={{ flexGrow: 1 }}
        >
          {tabs.map((tab) => (
            <Tab
              key={tab.path}
              value={tab.path}
              label={
                tab.path === "/feedback" && notifications?.unread_feedback ? (
                  <Badge color="secondary" badgeContent={notifications.unread_feedback} sx={{ pr: 1.5 }}>
                    {tab.label}
                  </Badge>
                ) : (
                  tab.label
                )
              }
              icon={tab.icon}
              iconPosition="start"
              data-track={`nav_${tab.path.slice(1).replace(/-/g, "_")}`}
            />
          ))}
        </Tabs>
        {user ? (
          <>
            <NotificationsMenu />
            <WalletMenu user={user} />
            <AccountMenu email={user.email} />
          </>
        ) : (
          <Button color="inherit" data-track="nav_log_in" onClick={() => navigate("/login")} sx={{ flexShrink: 0 }}>
            Log in
          </Button>
        )}
      </Toolbar>
    </AppBar>
  );
}

function AccountMenu({ email }: { email: string }) {
  const navigate = useNavigate();
  const { logout } = useAuth();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);

  const go = (path: string) => {
    setAnchor(null);
    navigate(path);
  };

  return (
    <>
      <Tooltip title="Account">
        <IconButton
          color="inherit"
          onClick={(event) => setAnchor(event.currentTarget)}
          aria-label="Account"
          aria-haspopup="menu"
          aria-expanded={anchor !== null}
        >
          <AccountCircleIcon />
        </IconButton>
      </Tooltip>
      <Menu
        anchorEl={anchor}
        open={anchor !== null}
        onClose={() => setAnchor(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
      >
        <MenuItem disabled sx={{ "&.Mui-disabled": { opacity: 1 } }}>
          <Typography variant="body2" color="text.secondary">
            {email}
          </Typography>
        </MenuItem>
        <Divider />
        <MenuItem data-track="nav_account" onClick={() => go("/account")}>
          <ListItemIcon>
            <SettingsIcon fontSize="small" />
          </ListItemIcon>
          Account
        </MenuItem>
        <MenuItem
          data-track="nav_log_out"
          onClick={() => {
            setAnchor(null);
            // Leave first, so a signed-in-only page doesn't send us to /login.
            navigate("/welcome", { replace: true });
            logout();
          }}
        >
          <ListItemIcon>
            <LogoutIcon fontSize="small" />
          </ListItemIcon>
          Log out
        </MenuItem>
      </Menu>
    </>
  );
}

function Footer() {
  const location = useLocation();

  return (
    <Box component="footer" sx={{ borderTop: 1, borderColor: "divider", py: 3, mt: "auto" }}>
      <Stack
        direction="row"
        spacing={1}
        justifyContent="center"
        divider={<Typography color="text.secondary">·</Typography>}
      >
        <Link component={RouterLink} to="/how-it-works" variant="body2" color="text.secondary" underline="hover">
          How it works
        </Link>
        <Link component={RouterLink} to={contactLink(location.pathname)} variant="body2" color="text.secondary" underline="hover">
          Contact
        </Link>
      </Stack>
    </Box>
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

// How long a page has to stay up to count as viewed. Pages that only
// redirect (like "/") are gone sooner, and so is React's double run of
// effects in development.
const PAGE_VIEW_DELAY_MS = 300;

// Pages whose ?from= says where the link to them was (see store.ts).
const PAGES_WITH_FROM = new Set(["/store", "/checkout"]);

function usePageViews() {
  const { pathname, search } = useLocation();
  const from = PAGES_WITH_FROM.has(pathname) ? new URLSearchParams(search).get("from") : null;

  useEffect(() => {
    const timer = setTimeout(() => track("page_view", from ? { from } : {}), PAGE_VIEW_DELAY_MS);
    return () => clearTimeout(timer);
    // Only a new page counts as a new view; from is read along with it.
  }, [pathname]);
}

function AppShell() {
  const { user, loading } = useAuth();
  const location = useLocation();
  usePageViews();

  return (
    <Box sx={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>
      <NavBar />
      <Container maxWidth="lg">
        <Box sx={{ py: 4 }}>
          {location.pathname !== "/verify-email" && <VerifyEmailBanner />}
          <Routes>
            <Route path="/" element={<DefaultRoute />} />
            <Route path="/welcome" element={<WelcomePage />} />
            <Route path="/leaderboard" element={<LeaderboardPage />} />
            <Route path="/how-it-works" element={<HowItWorksPage />} />
            <Route path="/contact" element={<ContactPage />} />
            <Route path="/unsubscribe" element={<UnsubscribePage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route
              path="/feedback"
              element={
                <RequireAuth>
                  <FeedbackPage />
                </RequireAuth>
              }
            />
            <Route path="/u/:username" element={<UserPage />} />
            <Route
              path="/login"
              element={
                loading ? null : user ? <Navigate to={location.state?.from ?? "/"} replace /> : <LoginPage />
              }
            />
            <Route
              path="/give-feedback"
              element={
                <RequireAuth>
                  <GiveFeedbackPage />
                </RequireAuth>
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
              path="/store"
              element={
                <RequireAuth>
                  <StorePage />
                </RequireAuth>
              }
            />
            <Route
              path="/checkout"
              element={
                <RequireAuth>
                  <CheckoutPage />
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
            <Route
              path="/admin/*"
              element={
                <RequireAuth>
                  <AdminPage />
                </RequireAuth>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Box>
      </Container>
      <Footer />
    </Box>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <NotificationsProvider>
        <AppShell />
      </NotificationsProvider>
    </AuthProvider>
  );
}
