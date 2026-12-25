import AccountCircleIcon from "@mui/icons-material/AccountCircle";
import AdminPanelSettingsOutlinedIcon from "@mui/icons-material/AdminPanelSettingsOutlined";
import EmojiEventsOutlinedIcon from "@mui/icons-material/EmojiEventsOutlined";
import HelpOutlineIcon from "@mui/icons-material/HelpOutline";
import HomeOutlinedIcon from "@mui/icons-material/HomeOutlined";
import HowToVoteOutlinedIcon from "@mui/icons-material/HowToVoteOutlined";
import LogoutIcon from "@mui/icons-material/Logout";
import MailOutlineIcon from "@mui/icons-material/MailOutline";
import MenuIcon from "@mui/icons-material/Menu";
import RateReviewOutlinedIcon from "@mui/icons-material/RateReviewOutlined";
import SettingsIcon from "@mui/icons-material/Settings";
import AppBar from "@mui/material/AppBar";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Container from "@mui/material/Container";
import Divider from "@mui/material/Divider";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import Link from "@mui/material/Link";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Toolbar from "@mui/material/Toolbar";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { useTheme } from "@mui/material/styles";
import { type ReactElement, useEffect, useState } from "react";
import { Navigate, Route, Link as RouterLink, Routes, useLocation, useNavigate } from "react-router-dom";

import { track } from "./analytics";
import { AuthProvider, useAuth } from "./AuthContext";
import { AboutYouGate, AboutYouProvider } from "./aboutYou";
import { NotificationsProvider } from "./notifications";
import AnalyticsConsentBanner from "./components/AnalyticsConsentBanner";
import Logo from "./components/Logo";
import NotificationsMenu from "./components/NotificationsMenu";
import HeldVotesMessage from "./components/HeldVotesMessage";
import VerifyEmailBanner from "./components/VerifyEmailBanner";
import WalletMenu from "./components/WalletMenu";
import AccountPage from "./pages/AccountPage";
import AdminPage from "./pages/AdminPage";
import CheckoutPage from "./pages/CheckoutPage";
import ComparePage from "./pages/ComparePage";
import ContactPage from "./pages/ContactPage";
import FeedbackPage from "./pages/FeedbackPage";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import GiveFeedbackPage from "./pages/GiveFeedbackPage";
import HomePage from "./pages/HomePage";
import HowItWorksPage from "./pages/HowItWorksPage";
import PrivacyPage from "./pages/PrivacyPage";
import LeaderboardPage from "./pages/LeaderboardPage";
import LoginPage from "./pages/LoginPage";
import ProfileEditPage from "./pages/ProfileEditPage";
import ResetPasswordPage from "./pages/ResetPasswordPage";
import StorePage from "./pages/StorePage";
import TermsPage from "./pages/TermsPage";
import UnsubscribePage from "./pages/UnsubscribePage";
import UserPage from "./pages/UserPage";
import VerifyEmailPage from "./pages/VerifyEmailPage";
import WelcomePage from "./pages/WelcomePage";

// The icon is only shown in the phone menu; the desktop tabs are text.
type NavTab = { path: string; label: string; icon: ReactElement };

// The bar is two groups: what you do here on the left, and the quieter
// links on the right. Home is the logo (and the first item of the phone
// menu); profiles, photos and feedback are on Home, and How it works is in
// the footer once logged in.
const HOME_TAB = { path: "/", label: "Home", icon: <HomeOutlinedIcon /> };
const LEADERBOARD_TAB = { path: "/leaderboard", label: "Leaderboard", icon: <EmojiEventsOutlinedIcon /> };
const CONTACT_TAB = { path: "/contact", label: "Contact", icon: <MailOutlineIcon /> };

const VOTE_TAB = { path: "/compare", label: "Vote", icon: <HowToVoteOutlinedIcon /> };

const MAIN_TABS: NavTab[] = [
  VOTE_TAB,
  { path: "/give-feedback", label: "Give feedback", icon: <RateReviewOutlinedIcon /> },
  LEADERBOARD_TAB,
];

// Anyone can vote; votes count once they sign up (docs/design/guest-voting.md).
const PUBLIC_MAIN_TABS: NavTab[] = [VOTE_TAB, LEADERBOARD_TAB];

const PUBLIC_TABS: NavTab[] = [
  { path: "/how-it-works", label: "How it works", icon: <HelpOutlineIcon /> },
  CONTACT_TAB,
];

const SECONDARY_TABS: NavTab[] = [CONTACT_TAB];

// Only for the accounts in ADMIN_EMAILS.
const ADMIN_TAB = { path: "/admin", label: "Admin", icon: <AdminPanelSettingsOutlinedIcon /> };

// Contact links say where they came from, for context on bug reports.
function contactLink(fromPath: string): string {
  return fromPath === "/contact" ? "/contact" : `/contact?from=${encodeURIComponent(fromPath)}`;
}

function isCurrent(tab: NavTab, pathname: string): boolean {
  if (tab.path === "/") return pathname === "/";
  return pathname === tab.path || pathname.startsWith(`${tab.path}/`);
}

function trackName(tab: NavTab): string {
  return tab.path === "/" ? "nav_home" : `nav_${tab.path.slice(1).replace(/-/g, "_")}`;
}

function NavTabs({ tabs, quiet = false }: { tabs: NavTab[]; quiet?: boolean }) {
  const location = useLocation();
  const navigate = useNavigate();
  const current = tabs.find((tab) => isCurrent(tab, location.pathname))?.path ?? false;

  return (
    <Tabs
      value={current}
      onChange={(_, value: string) => navigate(value === CONTACT_TAB.path ? contactLink(location.pathname) : value)}
      textColor="inherit"
      indicatorColor="secondary"
      variant="scrollable"
      scrollButtons="auto"
      sx={{
        flexShrink: quiet ? 0 : 1,
        "& .MuiTab-root": quiet ? { opacity: 0.75, fontSize: "0.8rem", minWidth: 0 } : { opacity: 0.9 },
        "& .MuiTab-root.Mui-selected": { opacity: 1 },
      }}
    >
      {tabs.map((tab) => (
        <Tab key={tab.path} value={tab.path} label={tab.label} data-track={trackName(tab)} />
      ))}
    </Tabs>
  );
}

// On narrow screens the tabs move into a menu that slides in from the left.
// The notification, wallet and account buttons stay in the bar so their
// badges stay visible.
function NavDrawer({
  open,
  onClose,
  main,
  secondary,
}: {
  open: boolean;
  onClose: () => void;
  main: NavTab[];
  secondary: NavTab[];
}) {
  const location = useLocation();
  const navigate = useNavigate();

  function go(tab: NavTab) {
    onClose();
    navigate(tab.path === CONTACT_TAB.path ? contactLink(location.pathname) : tab.path);
  }

  function item(tab: NavTab, quiet: boolean) {
    const selected = isCurrent(tab, location.pathname);
    return (
      <ListItemButton
        key={tab.path}
        selected={selected}
        aria-current={selected ? "page" : undefined}
        data-track={trackName(tab)}
        onClick={() => go(tab)}
      >
        <ListItemIcon sx={{ minWidth: 40, color: selected ? "primary.main" : undefined }}>{tab.icon}</ListItemIcon>
        <ListItemText
          primary={tab.label}
          primaryTypographyProps={
            quiet
              ? { variant: "body2", color: "text.secondary" }
              : { color: selected ? "primary.main" : undefined, fontWeight: selected ? 500 : undefined }
          }
        />
      </ListItemButton>
    );
  }

  return (
    <Drawer open={open} onClose={onClose}>
      <Box component="nav" aria-label="Main" sx={{ width: 250 }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, px: 2, py: 2 }}>
          <Logo sx={{ fontSize: 26 }} />
          <Typography variant="h6" component="span" sx={{ fontWeight: 600 }}>
            Profile Lab
          </Typography>
        </Box>
        <Divider />
        <List>{main.map((tab) => item(tab, false))}</List>
        <Divider />
        <List dense>{secondary.map((tab) => item(tab, true))}</List>
      </Box>
    </Drawer>
  );
}

function NavBar() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const theme = useTheme();
  const narrow = useMediaQuery(theme.breakpoints.down("md"), { noSsr: true });
  const [menuOpen, setMenuOpen] = useState(false);
  const main = user ? MAIN_TABS : PUBLIC_MAIN_TABS;
  const secondary = user ? (user.is_admin ? [...SECONDARY_TABS, ADMIN_TAB] : SECONDARY_TABS) : PUBLIC_TABS;

  return (
    <AppBar position="static">
      <Toolbar sx={narrow ? { px: { xs: 1, sm: 2 } } : undefined}>
        {narrow && (
          <IconButton
            color="inherit"
            edge="start"
            aria-label="Open menu"
            aria-haspopup="true"
            aria-expanded={menuOpen}
            data-track="nav_menu"
            onClick={() => setMenuOpen(true)}
            sx={{ mr: 0.5, ml: 0 }}
          >
            <MenuIcon />
          </IconButton>
        )}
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
          <Typography
            variant="h6"
            noWrap
            component="span"
            sx={{
              fontWeight: 600,
              // The smallest phones only have room for the mark.
              "@media (max-width: 349.95px)": { display: "none" },
            }}
          >
            Profile Lab
          </Typography>
        </Box>
        {narrow ? (
          <>
            <Box sx={{ flexGrow: 1 }} />
            <NavDrawer
              open={menuOpen}
              onClose={() => setMenuOpen(false)}
              main={user ? [HOME_TAB, ...main] : main}
              secondary={secondary}
            />
          </>
        ) : (
          <>
            <NavTabs tabs={main} />
            <Box sx={{ flexGrow: 1 }} />
            <NavTabs tabs={secondary} quiet />
          </>
        )}
        {user ? (
          <Stack direction="row" alignItems="center" sx={{ ml: 1, flexShrink: 0 }}>
            <NotificationsMenu />
            <WalletMenu user={user} />
            <AccountMenu email={user.email} />
          </Stack>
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
        <Link component={RouterLink} to="/privacy" variant="body2" color="text.secondary" underline="hover">
          Privacy
        </Link>
        <Link component={RouterLink} to="/terms" variant="body2" color="text.secondary" underline="hover">
          Terms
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
  return user ? <HomePage /> : <Navigate to="/welcome" replace />;
}

// How long a page has to stay up to count as viewed. Pages that only
// redirect (like "/" when logged out) are gone sooner, and so is React's double run of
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
    // eslint-disable-next-line react-hooks/exhaustive-deps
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
          <HeldVotesMessage />
          <Routes>
            <Route path="/" element={<DefaultRoute />} />
            <Route path="/welcome" element={<WelcomePage />} />
            <Route path="/leaderboard" element={<LeaderboardPage />} />
            <Route path="/how-it-works" element={<HowItWorksPage />} />
            <Route path="/contact" element={<ContactPage />} />
            <Route path="/privacy" element={<PrivacyPage />} />
            <Route path="/terms" element={<TermsPage />} />
            <Route path="/unsubscribe" element={<UnsubscribePage />} />
            <Route path="/verify-email" element={<VerifyEmailPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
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
                  <AboutYouGate where="give_feedback" doing="give feedback">
                    <GiveFeedbackPage />
                  </AboutYouGate>
                </RequireAuth>
              }
            />
            <Route
              path="/compare"
              element={
                // Open to everyone: without an account, votes are held until
                // they sign up (docs/design/guest-voting.md).
                loading ? null : user ? (
                  <AboutYouGate where="compare" doing="vote">
                    <ComparePage />
                  </AboutYouGate>
                ) : (
                  <ComparePage />
                )
              }
            />
            <Route path="/profiles" element={<Navigate to="/" replace />} />
            <Route
              path="/profiles/:profileId"
              element={
                <RequireAuth>
                  <ProfileEditPage />
                </RequireAuth>
              }
            />
            <Route path="/photos" element={<Navigate to="/" replace />} />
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
      <AnalyticsConsentBanner />
    </Box>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AboutYouProvider>
        <NotificationsProvider>
          <AppShell />
        </NotificationsProvider>
      </AboutYouProvider>
    </AuthProvider>
  );
}
