import "@fontsource-variable/dm-sans";
import { createTheme } from "@mui/material/styles";

/** The site's look: a deep plum with the logo's pink heart as the accent,
 *  a warm off-white page, DM Sans, and softer corners.
 *
 *  Corners are set per component, not with `shape.borderRadius`: `sx`
 *  multiplies numeric `borderRadius` values by it, so raising it would
 *  also round every bar and card that sets its own. */

const PLUM = "#4b2a6b";
// The heart's pink, darkened enough for white text on it to read.
const PINK = "#cc3366";

const theme = createTheme({
  palette: {
    primary: { main: PLUM },
    secondary: { main: PINK },
    background: { default: "#faf7f4", paper: "#ffffff" },
    text: { primary: "#231a2e", secondary: "#665d70" },
  },
  typography: {
    fontFamily: '"DM Sans Variable", system-ui, -apple-system, "Segoe UI", sans-serif',
    h1: { fontWeight: 700, letterSpacing: "-0.02em" },
    h2: { fontWeight: 700, letterSpacing: "-0.02em" },
    h3: { fontWeight: 700, letterSpacing: "-0.015em" },
    h4: { fontWeight: 700, letterSpacing: "-0.01em" },
    h5: { fontWeight: 650 },
    h6: { fontWeight: 650 },
    button: { textTransform: "none", fontWeight: 600 },
  },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: { root: { borderRadius: 10 } },
    },
    MuiTab: {
      styleOverrides: { root: { textTransform: "none", fontWeight: 600, fontSize: "0.95rem" } },
    },
    MuiPaper: {
      styleOverrides: { rounded: { borderRadius: 12 } },
    },
    MuiCard: {
      styleOverrides: { root: { borderRadius: 16 } },
    },
    MuiDialog: {
      styleOverrides: { paper: { borderRadius: 16 } },
    },
    MuiToggleButton: {
      styleOverrides: { root: { textTransform: "none" } },
    },
  },
});

export default theme;
